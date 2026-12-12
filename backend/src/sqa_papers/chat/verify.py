"""Post-answer verification (mpa style): every citing sentence is checked against its sources.

1. split the answer into claims: one per sentence that carries ``[Source n]`` markers,
2. mechanical number check: every number in the claim must occur in the cited text,
3. a judge model rates each claim ``supported | partial | unsupported`` (JSON),
4. mend: unsupported sentences are struck (``~~…~~``) in the answer; partial ones are kept.

The pure parts (1, 2, 4) need no model and are unit-tested.
"""

from __future__ import annotations

import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage

from . import citations, prompts, sources

log = logging.getLogger(__name__)

VERDICTS = ("supported", "partial", "unsupported")
MAX_CLAIMS = 40
_SENT_END = re.compile(r"(?<=[.!?])(?:\s*" + citations.CITE_RE.pattern + r")*\s+(?=[A-Z0-9\"'(\[*])")
_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*%?")
_YEARISH_CTX = re.compile(r"\b(?:19|20)\d{2}\b")


def split_sentences(text: str) -> list[str]:
    """Sentences of a Markdown answer; citation brackets after the full stop stay with the sentence."""
    out = []
    for block in re.split(r"\n\s*\n|\n(?=\s*(?:[-*]|\d+\.)\s)|\n(?=#)", text or ""):
        block = block.strip()
        if not block:
            continue
        start = 0
        for m in re.finditer(
            r"[.!?](?:\s*" + citations.CITE_RE.pattern + r")*(?=\s+[A-Z0-9\"'(*]|\s*$)", block
        ):
            out.append(block[start : m.end()].strip())
            start = m.end()
        if block[start:].strip():
            out.append(block[start:].strip())
    return out


def claims_of(answer: str, reg: dict) -> list[dict]:
    """``[{id, sentence, nos}]`` for every sentence citing known sources."""
    out = []
    known = sources.numbers(reg)
    for sent in split_sentences(answer):
        nos = [n for n in citations.cited_numbers(sent) if n in known]
        if nos:
            out.append({"id": len(out) + 1, "sentence": sent, "nos": nos})
    return out[:MAX_CLAIMS]


def _norm_num(tok: str) -> str:
    return tok.rstrip("%").replace(",", ".")


def numbers_in(text: str) -> list[str]:
    """Numbers stated in ``text`` (citation markers removed); bare 1-digit counts are ignored."""
    plain = citations.CITE_RE.sub(" ", text or "")
    plain = re.sub(r"(?:P|Fig\.?|Figure|Table|Tab\.|Eq\.|Section|§)\s*\d+(?:\.\d+)*", " ", plain, flags=re.I)
    return [t for t in _NUMBER.findall(plain) if len(_norm_num(t).replace(".", "")) > 1]


def missing_numbers(claim: str, cited_texts: list[str]) -> list[str]:
    """Numbers of ``claim`` that appear in none of the cited texts (normalised for 1,5 / 1.5)."""
    haystack = {_norm_num(t) for text in cited_texts for t in _NUMBER.findall(text or "")}
    return [t for t in numbers_in(claim) if _norm_num(t) not in haystack]


def parse_judgement(text: str) -> dict[int, dict]:
    """``{claim id: {verdict, reason}}`` from the judge's JSON (tolerates fences and noise)."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return {}
    out = {}
    for c in data.get("claims") or []:
        try:
            cid = int(c.get("id"))
        except (TypeError, ValueError, AttributeError):
            continue
        verdict = str(c.get("verdict") or "").lower().strip()
        verdict = {"partially": "partial", "partly": "partial", "refuted": "unsupported"}.get(
            verdict, verdict
        )
        if verdict in VERDICTS:
            out[cid] = {"verdict": verdict, "reason": str(c.get("reason") or "")[:300]}
    return out


def mend(answer: str, claims: list[dict]) -> str:
    """Strike the sentences of unsupported claims (keeps their markers visible for the UI)."""
    for c in claims:
        if c.get("verdict") == "unsupported" and c["sentence"] in answer:
            answer = answer.replace(c["sentence"], f"~~{c['sentence']}~~", 1)
    return answer


def _judge(llm, claims: list[dict]) -> dict[int, dict]:
    from ..llm import content_text, strip_think

    msgs = [
        SystemMessage(content=prompts.JUDGE_SYSTEM),
        HumanMessage(content=prompts.judge_user_message(claims)),
    ]
    return parse_judgement(strip_think(content_text(llm.invoke(msgs).content)))


def verify_answer(answer: str, reg: dict, emit=lambda _e: None, llm=None) -> tuple[str, list[dict]]:
    """Run the pass; returns ``(mended answer, claims with verdicts)`` and emits ``verify`` events."""
    claims = claims_of(answer, reg)
    if not claims:
        return answer, []
    emit({"type": "verify", "status": "active", "count": len(claims)})
    for c in claims:
        cited = sources.subset(reg, c["nos"])
        c["sources"] = [
            {
                "no": s["no"],
                "label": f"{s.get('ref')} {s.get('label') or ''}".strip(),
                "text": s.get("quote") or "",
            }
            for s in cited
        ]
        c["missing_numbers"] = missing_numbers(c["sentence"], [s["text"] for s in c["sources"]])
    try:
        if llm is None:
            from ..config import settings
            from ..llm import make_llm

            llm = make_llm(settings.llm_fast_model or None, thinking=False)
        verdicts = _judge(llm, claims)
    except Exception:  # noqa: BLE001 - verification is best effort; the answer stands
        log.warning("citation judge failed", exc_info=True)
        verdicts = {}
    for c in claims:
        v = verdicts.get(c["id"], {"verdict": None, "reason": ""})
        if c["missing_numbers"] and v.get("verdict") == "supported":
            v = {
                "verdict": "partial",
                "reason": "numbers not found in the source: " + ", ".join(c["missing_numbers"]),
            }
        c.update(v)
        c.pop("sources", None)
    mended = mend(answer, claims)
    emit({"type": "verify", "status": "done", "claims": claims})
    if mended != answer:
        emit({"type": "answer_patch", "text": mended})
    return mended, claims
