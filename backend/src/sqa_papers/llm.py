"""OpenAI-compatible LLM access (institute llm-proxy) and the offline mock.

Two ways in:

* :func:`make_llm` — a LangChain chat model (streaming, reasoning deltas kept) for the
  built-in agent (M4).
* :func:`chat_completion`, :func:`vision_completion`, :func:`embed`, :func:`rerank` — small blocking
  HTTP calls used by the access layer (claim verification, search, figure descriptions). Each returns
  ``None`` when the feature is not configured, so callers degrade gracefully (keyword-only search, no
  rerank).

``LLM_PROVIDER=mock`` routes everything to :mod:`sqa_papers.llm_mock` (deterministic, offline).
Ported from sqa-thesis-platform ``gutachten/agent/llm.py``.
"""

from __future__ import annotations

import base64
import functools
import json
import re
import threading
import time
from collections import OrderedDict
from typing import Any

import httpx

from . import llm_trace, llm_usage
from .config import settings

# Thinking off for short background calls. Qwen 3.x templates read `enable_thinking`; Qwen 4 reads
# `reasoning_effort` and refuses `enable_thinking=false` next to its default effort "high", so both
# are sent (templates ignore keys they do not use).
NO_THINKING_BODY: dict = {"chat_template_kwargs": {"enable_thinking": False, "reasoning_effort": "off"}}
# The llm-proxy answers 502/503/504 while no upstream inference server is reachable; that is
# usually over within seconds, so blocking calls retry a few times before giving up.
RETRY_STATUS = frozenset({502, 503, 504})
RETRY_DELAYS = (2.0, 5.0, 10.0)
_sleep = time.sleep  # tests replace it


def post_with_retries(url: str, **kwargs: Any) -> httpx.Response:
    """``httpx.post`` that retries connection errors and 502/503/504 (``RETRY_DELAYS``)."""
    for delay in (*RETRY_DELAYS, None):
        try:
            resp = httpx.post(url, **kwargs)
        except (httpx.ConnectError, httpx.RemoteProtocolError):
            if delay is None:
                raise
        else:
            if resp.status_code not in RETRY_STATUS or delay is None:
                return resp
        _sleep(delay)
    raise AssertionError("unreachable")


def _reasoning_of(message: Any) -> str:
    """``reasoning_content`` (vLLM ≤0.10, llama.cpp, DeepSeek) or ``reasoning`` (vLLM 0.11+)."""
    if not isinstance(message, dict):
        return ""
    for key in ("reasoning_content", "reasoning"):
        text = message.get(key)
        if text and isinstance(text, str):
            return text
    return ""


@functools.lru_cache(maxsize=1)
def _trace_handler_class():
    from langchain_core.callbacks import BaseCallbackHandler

    class TraceHandler(BaseCallbackHandler):
        """Records every request a LangChain chat model sends (:mod:`sqa_papers.llm_trace`)."""

        def __init__(self, model: str) -> None:
            self.model = model

        def on_chat_model_start(self, serialized, messages, **kwargs) -> None:  # noqa: ANN001
            llm_trace.record("chat", self.model)

        def on_llm_end(self, response, **kwargs) -> None:  # noqa: ANN001
            llm_usage.record("chat", self.model, *llm_usage.from_langchain(response))

    return TraceHandler


@functools.lru_cache(maxsize=1)
def reasoning_chat_class():
    """ChatOpenAI subclass that keeps the provider's reasoning deltas.

    ``langchain_openai`` drops unknown fields such as ``reasoning_content``; this copies them into
    ``additional_kwargs["reasoning_content"]`` for streamed chunks and blocking results alike."""
    from langchain_core.messages import AIMessage, AIMessageChunk
    from langchain_openai import ChatOpenAI

    class ReasoningChatOpenAI(ChatOpenAI):
        def _convert_chunk_to_generation_chunk(self, chunk, default_chunk_class, base_generation_info):
            generation = super()._convert_chunk_to_generation_chunk(
                chunk, default_chunk_class, base_generation_info
            )
            if generation is None or not isinstance(generation.message, AIMessageChunk):
                return generation
            choices = chunk.get("choices") or chunk.get("chunk", {}).get("choices") or []
            if choices:
                text = _reasoning_of(choices[0].get("delta"))
                if text:
                    generation.message.additional_kwargs["reasoning_content"] = text
            return generation

        def _get_request_payload(self, input_, *, stop=None, **kwargs):
            payload = super()._get_request_payload(input_, stop=stop, **kwargs)
            # langchain-openai renames max_tokens → max_completion_tokens (OpenAI-only spelling).
            # vLLM, llama.cpp and Ollama understand max_tokens; the llm-proxy forwards the body
            # verbatim, so the OpenAI-only name would silently drop the limit upstream.
            if "max_completion_tokens" in payload:
                payload["max_tokens"] = payload.pop("max_completion_tokens")
            return payload

        def _create_chat_result(self, response, generation_info=None):
            result = super()._create_chat_result(response, generation_info)
            dump = getattr(response, "model_dump", None)
            raw = response if isinstance(response, dict) else (dump() if callable(dump) else {})
            for generation, choice in zip(result.generations, raw.get("choices") or [], strict=False):
                text = _reasoning_of((choice or {}).get("message"))
                if text and isinstance(generation.message, AIMessage):
                    generation.message.additional_kwargs["reasoning_content"] = text
            return result

    return ReasoningChatOpenAI


def make_llm(
    model: str | None = None,
    *,
    tools: list[dict] | None = None,
    thinking: bool = True,
    max_tokens: int = 16000,
    temperature: float = 0.3,
):
    """A streaming chat model with ``tools`` (OpenAI function schemas) bound when given."""
    name = model or settings.llm_model
    if settings.llm_provider == "mock":
        from .llm_mock import mock_chat_model

        llm = mock_chat_model(name)
        llm.callbacks = [_trace_handler_class()(name)]
    else:
        cls = reasoning_chat_class()
        llm = cls(
            model=name,
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key or "none",
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=settings.llm_timeout,
            max_retries=1,
            streaming=True,
            stream_usage=True,  # stream_options.include_usage: the last chunk carries the usage
            extra_body=None if thinking else dict(NO_THINKING_BODY),
            callbacks=[_trace_handler_class()(name)],
        )
    return llm.bind_tools(tools) if tools else llm


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.llm_api_key or 'none'}"}


def chat_completion(
    messages: list[dict],
    *,
    model: str | None = None,
    thinking: bool = False,
    max_tokens: int = 2000,
    temperature: float = 0.0,
    json_object: bool = False,
    timeout: float | None = None,
) -> str:
    """One blocking chat completion; returns the answer text without any ``<think>`` block."""
    llm_trace.record("chat", model or settings.llm_model)
    if settings.llm_provider == "mock":
        from .llm_mock import complete, message_text, tokens

        answer = complete(messages)
        llm_usage.record("chat", model or settings.llm_model, tokens(message_text(messages)), tokens(answer))
        return answer
    body: dict[str, Any] = {
        "model": model or settings.llm_model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": False,
    }
    if not thinking:
        body.update(NO_THINKING_BODY)
    if json_object:
        body["response_format"] = {"type": "json_object"}
    resp = post_with_retries(
        f"{settings.llm_base_url}/chat/completions",
        json=body,
        headers=_headers(),
        timeout=timeout or settings.llm_timeout,
    )
    return _answer("chat", body["model"], resp)


def _answer(role: str, model: str, resp: httpx.Response) -> str:
    """The answer text of a chat-completions response; records its usage."""
    resp.raise_for_status()
    data = resp.json()
    llm_usage.record(role, model, *llm_usage.from_openai(data))
    choice = (data.get("choices") or [{}])[0]
    return strip_think(content_text((choice.get("message") or {}).get("content")))


def vision_completion(prompt: str, png: bytes, *, model: str, max_tokens: int = 600,
                      json_object: bool = False, timeout: float | None = None) -> str:
    """One blocking request to the vision model (``LLM_VISION_MODEL``, behind the llm-proxy like every
    model): ``prompt`` and one PNG. The only path image pixels take to a model; ``LLM_PROVIDER=mock``
    answers offline (``llm_mock.vision``)."""
    llm_trace.record("vision", model)
    if settings.llm_provider == "mock":
        from .llm_mock import tokens, vision

        answer = vision(prompt, png)
        llm_usage.record("vision", model, tokens(prompt) + len(png) // 1024, tokens(answer))
        return answer
    url = "data:image/png;base64," + base64.b64encode(png).decode()
    content = [{"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": url}}]
    body: dict[str, Any] = {"model": model, "max_tokens": max_tokens, "stream": False,
                            "messages": [{"role": "user", "content": content}], **NO_THINKING_BODY}
    if json_object:
        body["response_format"] = {"type": "json_object"}
    resp = post_with_retries(f"{settings.llm_base_url}/chat/completions", json=body, headers=_headers(),
                             timeout=timeout or settings.llm_timeout)
    return _answer("vision", model, resp)


def embed(texts: list[str], *, timeout: float = 60) -> list[list[float]] | None:
    """Embeddings via ``/v1/embeddings``; ``None`` when ``EMBED_MODEL`` is unset or the call fails."""
    if not settings.embed_model or not texts:
        return None
    llm_trace.record("embed", settings.embed_model, len(texts))
    if settings.llm_provider == "mock":
        from .llm_mock import embed as mock_embed
        from .llm_mock import tokens

        llm_usage.record("embed", settings.embed_model, sum(tokens(t) for t in texts))
        return mock_embed(texts)
    try:
        resp = httpx.post(
            f"{settings.embed_base_url}/embeddings",
            json={"model": settings.embed_model, "input": texts},
            headers=_headers(),
            timeout=timeout,
        )
        resp.raise_for_status()
        llm_usage.record("embed", settings.embed_model, *llm_usage.from_openai(resp.json()))
        rows = sorted(resp.json().get("data") or [], key=lambda r: r.get("index", 0))
        return [r["embedding"] for r in rows]
    except (httpx.HTTPError, KeyError, ValueError):
        return None


QUERY_CACHE_SIZE = 1024
_QUERY_CACHE: OrderedDict[tuple[str, str], list[float]] = OrderedDict()
_QUERY_LOCK = threading.Lock()


def embed_queries(texts: list[str], *, timeout: float = 60) -> list[list[float] | None] | None:
    """Query vectors for ``texts``, the missing ones in ONE request; ``None`` when embeddings are off.

    Search queries repeat (a claim checked against several papers, the agent re-asking, the reader's
    search box), and every request to the embedding model between two chat requests may make the
    server swap models (docs/develop/llm-calls.md). So vectors are kept in a process-wide LRU cache
    keyed by model and text, and callers that know several queries ahead embed them together."""
    model = settings.embed_model
    if not model:
        return None
    with _QUERY_LOCK:
        missing = list(dict.fromkeys(t for t in texts if (model, t) not in _QUERY_CACHE))
    fresh = dict(zip(missing, embed(missing, timeout=timeout) or [], strict=False)) if missing else {}
    with _QUERY_LOCK:
        out = [fresh.get(text) or _QUERY_CACHE.get((model, text)) for text in texts]
        for text, vec in zip(texts, out, strict=True):
            if vec is not None:
                _QUERY_CACHE[(model, text)] = vec
                _QUERY_CACHE.move_to_end((model, text))
        while len(_QUERY_CACHE) > QUERY_CACHE_SIZE:
            _QUERY_CACHE.popitem(last=False)
    return out


def embed_query(text: str, *, timeout: float = 60) -> list[float] | None:
    """One query vector (cached, :func:`embed_queries`)."""
    return (embed_queries([text], timeout=timeout) or [None])[0]


def rerank(query: str, documents: list[str], *, timeout: float = 60) -> list[float] | None:
    """Relevance scores via ``/v1/rerank`` (vLLM/Jina shape); ``None`` when off or failing."""
    if not settings.rerank_model or not documents:
        return None
    llm_trace.record("rerank", settings.rerank_model, len(documents))
    if settings.llm_provider == "mock":
        return None
    try:
        resp = httpx.post(
            f"{settings.llm_base_url}/rerank",
            json={"model": settings.rerank_model, "query": query, "documents": documents},
            headers=_headers(),
            timeout=timeout,
        )
        resp.raise_for_status()
        llm_usage.record("rerank", settings.rerank_model, *llm_usage.from_openai(resp.json()))
        scores = [0.0] * len(documents)
        for row in resp.json().get("results") or []:
            scores[int(row["index"])] = float(row.get("relevance_score", row.get("score", 0.0)))
        return scores
    except (httpx.HTTPError, KeyError, ValueError, IndexError):
        return None


_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def parse_json_object(text: str) -> dict | None:
    """First JSON object in a model answer (tolerates code fences, prose and think blocks)."""
    text = strip_think(text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):] if "{" in text else text
    try:
        value = json.loads(text)
        return value if isinstance(value, dict) else None
    except ValueError:
        pass
    match = _JSON_OBJECT.search(text)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def finish_reason(message: Any) -> str:
    """``finish_reason`` of an (accumulated) streamed message, e.g. ``length`` when cut off."""
    meta = getattr(message, "response_metadata", None) or {}
    reason = meta.get("finish_reason") if isinstance(meta, dict) else None
    return str(reason or "")


def reasoning_text(message: Any) -> str:
    """Reasoning delta/text carried by a message chunk (any of the usual keys)."""
    kwargs = getattr(message, "additional_kwargs", None) or {}
    for key in ("reasoning_content", "reasoning", "thinking"):
        value = kwargs.get(key)
        if value and isinstance(value, str):
            return value
    return ""


def content_text(content: Any) -> str:
    """Message content as plain text (content may be a list of blocks)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text") or ""))
        return "".join(parts)
    return "" if content is None else str(content)


class ThinkSplitter:
    """Routes ``<think>…</think>`` inside streamed *content* to reasoning.

    Qwen/DeepSeek-style models served without a reasoning parser (vLLM, llama.cpp, Ollama) put
    their thinking into the content. Tags may be split across chunks. When the chat template
    already opened the block in the prompt, only ``</think>`` shows up: the content streamed so
    far was reasoning, which :meth:`feed` reports as one ``("retract", text)`` piece (the caller
    discards the streamed answer and re-emits ``text`` as reasoning). Only the first think block
    is special; ``answer`` collects the clean answer text.
    """

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self.buf = ""
        self.inside = False
        self.closed = False  # the (first) think block is over
        self.answer = ""

    def _hold(self) -> int:
        """Length of a trailing partial tag that must wait for the next chunk."""
        for k in range(min(len(self.buf), len(self.CLOSE) - 1), 0, -1):
            tail = self.buf[-k:]
            if self.CLOSE.startswith(tail) or (not self.inside and self.OPEN.startswith(tail)):
                return k
        return 0

    def _text(self, out: list, text: str) -> None:
        if not self.answer:
            text = text.lstrip()
        if text:
            self.answer += text
            out.append(("text", text))

    def feed(self, text: str) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        self.buf += text or ""
        while self.buf:
            if self.inside:
                i = self.buf.find(self.CLOSE)
                if i < 0:
                    k = self._hold()
                    piece, self.buf = self.buf[: len(self.buf) - k], self.buf[len(self.buf) - k :]
                    if piece:
                        out.append(("reasoning", piece))
                    break
                if i:
                    out.append(("reasoning", self.buf[:i]))
                self.buf = self.buf[i + len(self.CLOSE) :]
                self.inside, self.closed = False, True
                continue
            if self.closed:
                self._text(out, self.buf)
                self.buf = ""
                break
            o, c = self.buf.find(self.OPEN), self.buf.find(self.CLOSE)
            if c >= 0 and (o < 0 or c < o):  # orphan </think>: everything so far was thinking
                out.append(("retract", self.answer + self.buf[:c]))
                self.answer = ""
                self.buf = self.buf[c + len(self.CLOSE) :]
                self.closed = True
                continue
            if o >= 0:
                self._text(out, self.buf[:o])
                self.buf = self.buf[o + len(self.OPEN) :]
                self.inside = True
                continue
            k = self._hold()
            piece, self.buf = self.buf[: len(self.buf) - k], self.buf[len(self.buf) - k :]
            self._text(out, piece)
            break
        return out

    def flush(self) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        rest, self.buf = self.buf, ""
        if rest:
            if self.inside:
                out.append(("reasoning", rest))
            else:
                self._text(out, rest)
        return out


def strip_think(text: str) -> str:
    """Answer text without a ``<think>`` block (blocking calls, subagent digests)."""
    splitter = ThinkSplitter()
    splitter.feed(text or "")
    splitter.flush()
    return splitter.answer
