"""Deterministic offline LLM for tests and for running without the llm-proxy.

* :func:`complete` answers blocking calls. A system prompt containing ``VERIFY_JUDGE``
  gets a claim-verification verdict computed from word overlap between the claim and the
  candidates listed in the user message (a candidate runs until the next ``[key]`` line, so a
  code span's numbered lines count); ``ASK_CLASSIFY`` and the reading prompts of ``access.ask_reading`` get a
  keyword sort and one cited sentence; anything else gets a short echo.
* :func:`vision` stands in for the vision model (it sees the mean colour of the picture).
* :func:`embed` returns tiny hashed bag-of-words vectors (stable across runs).
* :func:`mock_chat_model` is a LangChain chat model for the agent loop (M4 extends it).
* :func:`tokens` is the token count every mock call reports (``llm_usage``): one per 4 characters.
"""

from __future__ import annotations

import hashlib
import json
import math
import re

_WORD = re.compile(r"[^\W_]{3,}", re.UNICODE)
_CANDIDATE = re.compile(r"^\[(?P<key>[^\]]+)\]\s*(?:\(p\.\s*\d+\)\s*)?(?P<text>.+)$", re.MULTILINE)
_CLAIM = re.compile(r"^CLAIM:\s*(?P<claim>.+)$", re.MULTILINE)
_CITE_MARK = re.compile(r"\[cite:[^\]]*\]")  # the link checker's citation markers are not claim words

_VERBATIM = re.compile(r"verbatim|word for word|full text|wörtlich", re.IGNORECASE)

EMBED_DIM = 64


def tokens(text: str) -> int:
    """Deterministic token count of the mock models: ceil(characters / 4)."""
    return -(-len(text or "") // 4)


def message_text(messages) -> str:  # noqa: ANN001 - dicts or LangChain messages
    """All message contents joined, the mock's prompt for :func:`tokens`."""
    parts = [m.get("content") if isinstance(m, dict) else getattr(m, "content", "") for m in messages]
    return "\n".join(p if isinstance(p, str) else str(p or "") for p in parts)


def words(text: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(text or "")}


def overlap(claim: str, text: str) -> float:
    """Share of the claim's words that occur in ``text`` (0..1)."""
    cw = words(claim)
    return len(cw & words(text)) / len(cw) if cw else 0.0


def judge(claim: str, candidates: list[tuple[str, str]]) -> dict:
    """A verdict dict in the shape the real judge must return."""
    scored = sorted(((overlap(claim, text), key) for key, text in candidates), reverse=True)
    if not scored or scored[0][0] < 0.3:
        return {"label": "not_found", "evidence": [], "rationale": "No candidate sentence matches."}
    best, key = scored[0]
    label = "supported" if best >= 0.6 else "partially"
    return {"label": label, "evidence": [key], "rationale": f"Word overlap {best:.2f} with {key}."}


def complete(messages: list[dict]) -> str:
    system = " ".join(str(m.get("content") or "") for m in messages if m.get("role") == "system")
    user = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "user")
    if "VERIFY_JUDGE" in system:
        claim_m = _CLAIM.search(user)
        claim = _CITE_MARK.sub("", claim_m.group("claim")).strip() if claim_m else ""
        found = list(_CANDIDATE.finditer(user))
        ends = [m.start() for m in found[1:]] + [len(user)]
        cands = [(m.group("key"), user[m.start("text"):end]) for m, end in zip(found, ends, strict=True)]
        return json.dumps(judge(claim, cands))
    if "ASK_CLASSIFY" in system:
        return json.dumps({"kind": "reproduction" if _VERBATIM.search(user) else "question",
                           "scope": "paper" if re.search(r"summar|zusammenfass", user, re.I) else "part"})
    if any(role in system for role in ("ASK_PAPER", "ASK_NOTES", "ASK_MERGE")):
        question = user.rsplit("QUESTION:", 1)[-1]
        best = max(_CANDIDATE.finditer(user), key=lambda m: overlap(question, m.group("text")), default=None)
        return f"(mock) The paper addresses this [{best.group('key')}]." if best else "(mock) No text."
    return f"(mock) {user[:200]}"


def embed(texts: list[str]) -> list[list[float]]:
    out = []
    for text in texts:
        vec = [0.0] * EMBED_DIM
        for w in words(text):
            vec[int(hashlib.sha1(w.encode()).hexdigest(), 16) % EMBED_DIM] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        out.append([v / norm for v in vec])
    return out


def mock_chat_model(model_name: str = "mock"):
    """Deterministic offline chat model for dev and tests.

    Turn script: if tools are bound and no tool result is in the conversation yet, call
    ``search`` with the last user message; otherwise answer from the latest tool output and
    cite ``[Source 1]`` when the output carries a source number.
    """
    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    class MockChat(BaseChatModel):
        name_: str = model_name
        tool_names: list[str] = []

        @property
        def _llm_type(self) -> str:
            return "sqa-mock"

        def bind_tools(self, tools, **kwargs):  # noqa: ANN001 - LangChain signature
            names = [t["function"]["name"] if "function" in t else t.get("name", "") for t in tools]
            return self.model_copy(update={"tool_names": names})

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):  # noqa: ANN001
            question = next((m.content for m in reversed(messages) if isinstance(m, HumanMessage)), "")
            tool_out = [m for m in messages if isinstance(m, ToolMessage)]
            after_question = bool(tool_out) and messages.index(tool_out[-1]) > max(
                i for i, m in enumerate(messages) if isinstance(m, HumanMessage))
            if "search" in self.tool_names and not after_question:
                msg = AIMessage(content="", tool_calls=[{
                    "name": "search", "args": {"query": str(question)[:200]},
                    "id": f"mock-{len(messages)}", "type": "tool_call"}])
            else:
                last = str(tool_out[-1].content) if tool_out else ""
                cite = " [Source 1]" if "Source 1" in last or "[1]" in last else ""
                msg = AIMessage(content=f"(mock {self.name_}) Answer based on the search results.{cite}")
            prompt = tokens(message_text(messages))
            completion = tokens(str(msg.content)) + len(msg.tool_calls)
            msg.usage_metadata = {"input_tokens": prompt, "output_tokens": completion,
                                  "total_tokens": prompt + completion}
            return ChatResult(generations=[ChatGeneration(message=msg)])

    return MockChat()


_COLOURS = {"black": (0, 0, 0), "white": (255, 255, 255), "gray": (128, 128, 128), "red": (220, 40, 40),
            "green": (40, 160, 60), "blue": (40, 80, 220), "yellow": (230, 210, 40)}
_SENTENCE = re.compile(r"^SENTENCE:\s*(?P<sentence>.+)$", re.MULTILINE)


def colour_of(png: bytes) -> tuple[str, int, int]:
    """(nearest colour name of the mean pixel, width, height) of a PNG."""
    import io

    from PIL import Image, ImageStat

    img = Image.open(io.BytesIO(png), formats=["PNG"]).convert("RGB")
    mean = ImageStat.Stat(img).mean
    name = min(_COLOURS, key=lambda c: sum((a - b) ** 2 for a, b in zip(_COLOURS[c], mean, strict=True)))
    return name, img.width, img.height


def vision(prompt: str, png: bytes) -> str:
    """The offline vision model: it sees only the mean colour of the picture it gets. A prompt with
    ``VISION_JUDGE`` gets a verdict: ``supported`` when the sentence names that colour, else
    ``not_found``; any other prompt a one-line description."""
    colour, width, height = colour_of(png)
    description = f"(mock) A {width}×{height} px picture, mostly {colour}."
    if "VISION_JUDGE" not in prompt:
        return description
    found = _SENTENCE.search(prompt)
    named = colour in words(found.group("sentence") if found else "")
    rationale = f"The region is mostly {colour}" + (", as the sentence says." if named
                                                    else "; the sentence says nothing of it.")
    return json.dumps({"description": description, "label": "supported" if named else "not_found",
                       "rationale": rationale})
