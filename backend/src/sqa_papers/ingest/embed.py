"""Chunk embeddings through the llm-proxy's OpenAI-compatible `/v1/embeddings` endpoint.

Off unless `EMBED_MODEL` is set. One bad input never costs the whole paper its vectors:

* chunks go out in batches of ``BATCH``; before each request background work yields to
  streaming chat turns (:mod:`sqa_papers.llm_priority`);
* transient failures (timeout, connection error, 408, 429, 5xx) are retried up to ``RETRIES``
  times with exponential backoff; a ``Retry-After`` header wins (capped at ``MAX_DELAY``);
* a batch the endpoint refuses (any other 4xx, a malformed answer) is split in halves until the
  refused inputs are isolated; each of those is cleaned (:func:`clean`) and tried once more;
* a vector that is empty or not finite counts as refused for its input;
* auth errors (401/403) and a service still failing after the retries stop the run: the
  remaining chunks stay without vector.

Every vector that worked is kept. Chunks without one are still found by the keyword arms of
search (:mod:`sqa_papers.access.search`). The outcome lands in `papers.metadata.ingest.embedding`.
"""

from __future__ import annotations

import logging
import math
import re
import time
import unicodedata
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

import httpx

from .. import llm_priority, llm_trace, llm_usage
from ._cfg import llm_base, llm_headers, setting

log = logging.getLogger(__name__)
BATCH = 32
RETRIES = 3
BACKOFF = 1.0  # seconds before the first retry; doubles per attempt
MAX_DELAY = 60.0
DEFAULT_MAX_CHARS = 2000  # ~500 tokens: fits even 512-token embedding models
FAILED_CAP = 50  # failed chunk positions kept in the summary
_FATAL = (401, 403)
_TRANSIENT = (408, 429)
# C0/C1 controls (NUL included), zero-width and bidi marks, BOM, replacement char, lone surrogates.
_JUNK = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f​-‏ -‮⁠-⁤"
                   r"﻿�\ud800-\udfff]")
_sleep = time.sleep  # tests replace it


def enabled() -> bool:
    return bool(setting("EMBED_MODEL"))


def max_chars() -> int:
    try:
        return max(1, int(setting("EMBED_MAX_CHARS", str(DEFAULT_MAX_CHARS)) or DEFAULT_MAX_CHARS))
    except ValueError:
        return DEFAULT_MAX_CHARS


def clean(text: str) -> str:
    """Input the endpoint is likelier to accept: no control or invisible characters, single spaces,
    at most ``EMBED_MAX_CHARS`` characters."""
    text = _JUNK.sub(" ", unicodedata.normalize("NFKC", text or ""))
    return " ".join(text.split())[: max_chars()].rstrip()


class EmbedError(Exception):
    """``kind``: ``refused`` (this input will not work as sent), ``transient`` (try again later) or
    ``fatal`` (stop: auth)."""

    def __init__(self, message: str, kind: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.kind, self.retry_after = kind, retry_after


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
    except (TypeError, ValueError):
        return None


def _http_error(resp: httpx.Response) -> EmbedError:
    status = resp.status_code
    kind = ("fatal" if status in _FATAL else
            "transient" if status in _TRANSIENT or status >= 500 else "refused")
    # Only the status: the body may echo the (paper) input back.
    return EmbedError(f"HTTP {status}", kind, _retry_after(resp.headers.get("Retry-After")))


def _usable(vec) -> bool:
    return (isinstance(vec, list) and bool(vec)
            and all(isinstance(v, (int, float)) and math.isfinite(v) for v in vec))


def _delay(exc: EmbedError, attempt: int) -> float:
    wait = exc.retry_after if exc.retry_after is not None else BACKOFF * 2 ** attempt
    return min(wait, MAX_DELAY)


@dataclass
class EmbedOutcome:
    vectors: list[list[float] | None]
    retries: int = 0
    stopped: str | None = None  # why the run ended early, if it did

    @property
    def failed(self) -> list[int]:
        return [i for i, v in enumerate(self.vectors) if v is None]

    def summary(self) -> dict:
        """``{embedded, total, failed: [chunk positions, capped], retries?, stopped?}``."""
        failed = self.failed
        out: dict = {"embedded": len(self.vectors) - len(failed), "total": len(self.vectors),
                     "failed": failed[:FAILED_CAP]}
        if self.retries:
            out["retries"] = self.retries
        if self.stopped:
            out["stopped"] = self.stopped
        return out


class _Run:
    def __init__(self, client: httpx.Client, model: str, texts: list[str]) -> None:
        self.client, self.model, self.texts = client, model, texts
        self.outcome = EmbedOutcome(vectors=[None] * len(texts))

    def post(self, inputs: list[str]) -> list[list[float] | None]:
        """One request; unusable vectors come back as None. Raises :class:`EmbedError`."""
        llm_priority.yield_to_turns()
        llm_trace.record("embed", self.model, len(inputs))
        try:
            resp = self.client.post("embeddings", json={"model": self.model, "input": inputs})
        except httpx.TransportError as exc:  # timeouts, refused connections, protocol errors
            raise EmbedError(type(exc).__name__, "transient") from exc
        except UnicodeEncodeError as exc:  # e.g. a lone surrogate from a broken text layer
            raise EmbedError("input not encodable", "refused") from exc
        if resp.status_code >= 400:
            raise _http_error(resp)
        try:
            body = resp.json()
            llm_usage.record("embed", self.model, *llm_usage.from_openai(body))
            rows = sorted(body["data"], key=lambda r: r["index"])
            vectors = [r["embedding"] for r in rows]
        except (KeyError, TypeError, ValueError) as exc:
            raise EmbedError("malformed response", "refused") from exc
        if len(vectors) != len(inputs):
            raise EmbedError("vector count does not match the inputs", "refused")
        return [v if _usable(v) else None for v in vectors]

    def post_with_retries(self, inputs: list[str]) -> list[list[float] | None]:
        for attempt in range(RETRIES + 1):
            try:
                return self.post(inputs)
            except EmbedError as exc:
                if exc.kind != "transient" or attempt == RETRIES:
                    raise
                self.outcome.retries += 1
                _sleep(_delay(exc, attempt))
        raise AssertionError("unreachable")

    def embed(self, idx: list[int]) -> None:
        """Vectors for ``texts[idx]``: refused batches are halved, refused single inputs cleaned."""
        try:
            vectors = self.post_with_retries([self.texts[i] for i in idx])
        except EmbedError as exc:
            if exc.kind != "refused":
                raise
            if len(idx) == 1:
                self.retry_cleaned(idx[0])
            else:
                self.embed(idx[: len(idx) // 2])
                self.embed(idx[len(idx) // 2:])
            return
        for i, vec in zip(idx, vectors, strict=True):
            if vec is None:
                self.retry_cleaned(i)
            else:
                self.outcome.vectors[i] = vec

    def retry_cleaned(self, i: int) -> None:
        text = clean(self.texts[i])
        if not text or text == self.texts[i]:
            return  # nothing to clean: the same input would be refused again
        try:
            self.outcome.vectors[i] = self.post_with_retries([text])[0]
        except EmbedError as exc:
            if exc.kind != "refused":
                raise
            log.info("embedding input %d refused even after cleaning (%d chars)", i, len(text))


def embed_texts(texts: list[str], *, transport: httpx.BaseTransport | None = None) -> EmbedOutcome | None:
    """Embed ``texts`` (chunk order); ``None`` when embeddings are off. Never raises for the service."""
    model = setting("EMBED_MODEL")
    if not model or not texts:
        return None
    timeout = float(setting("LLM_TIMEOUT", "300") or 300)
    with httpx.Client(base_url=llm_base() + "/", timeout=timeout, headers=llm_headers(),
                      transport=transport) as client:
        run = _Run(client, model, texts)
        for start in range(0, len(texts), BATCH):
            try:
                run.embed(list(range(start, min(start + BATCH, len(texts)))))
            except EmbedError as exc:
                log.warning("embedding stopped at chunk %d of %d: %s", start, len(texts), exc)
                run.outcome.stopped = str(exc)
                break
    return run.outcome


def to_pgvector(vec: list[float] | None) -> str | None:
    return None if vec is None else "[" + ",".join(f"{v:.6g}" for v in vec) + "]"
