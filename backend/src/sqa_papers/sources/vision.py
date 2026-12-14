"""The vision judge for image evidence (ADR 2 §6; user decision 2026-12-14: "vision judge, but only if
a VLM is configured").

Only when ``LLM_VISION_MODEL`` is set: the cited region (or the whole image) is cropped, scaled to at
most ``MAX_SIDE`` px and sent with the sentence to that model through ``llm.vision_completion``, the
one path image pixels take to a model (internal, behind the institute llm-proxy; confidential sources
included, like the checker's text judge). Nothing else ever sends pixels out.

What the model says about the region (``description``) is stored in ``source_vision`` per version,
region and model, **beside** the version and never in its ``text_layer`` (the invariant "VLM output
never overwrites the text layer"); its verdict on the sentence goes to the claim's
``check_result.vision[]``. Without a vision model the checker answers ``cannot_judge`` "images are
verified by people" and people judge.
"""

from __future__ import annotations

import logging

import httpx

from .. import db, llm, llm_priority
from ..access.common import AccessError
from ..config import settings
from . import pixels, resolve

log = logging.getLogger(__name__)

MAX_SIDE = 1536
LABELS = ("supported", "partially", "refuted", "not_found")
PROMPT = """VISION_JUDGE
You check one link in a scientific manuscript: a sentence the author wrote and an image region (a plot,
a screenshot, a diagram, a photo) cited as its support. Use ONLY the image, no outside knowledge, and do
not guess values you cannot read. Answer with one JSON object and nothing else:
{{"description": "<what the region shows: kind of picture, axes and units, series, legible values and
labels; written without regard to the sentence>",
 "label": "supported" | "partially" | "refuted" | "not_found",
 "rationale": "<one or two sentences: what the image shows for or against the sentence>"}}
- supported: the image shows what the sentence says (numbers must match what is legible).
- partially: some of it is shown, other parts are missing, weaker or narrower.
- refuted: the image contradicts the sentence.
- not_found: the image does not address the sentence.
SENTENCE: {sentence}"""


def model() -> str | None:
    """The configured vision model, or None (then images are verified by people only)."""
    return settings.llm_vision_model or None


def _shas(version_ids: list[str]) -> dict[str, str]:
    with db.connection() as conn:
        rows = conn.execute("SELECT id, sha256 FROM source_versions WHERE id = ANY(%s::uuid[])",
                            (version_ids,)).fetchall()
    return {str(r["id"]): r["sha256"] for r in rows}


def store(version_id: str, region: str, model_name: str, description: str) -> None:
    """Keep a description in ``source_vision`` (one row per version, region and model; the newest wins)."""
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO source_vision (version_id, region, model, description) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (version_id, region, model) DO UPDATE SET description = EXCLUDED.description, "
            "created_at = now()", (str(version_id), region, model_name, description[:4000]))


def descriptions(conn, version_id: str, region: str) -> list[dict]:
    """What vision models said about a region of a version (``region`` '' = the whole image)."""
    rows = conn.execute("SELECT region, model, description, created_at FROM source_vision "
                        "WHERE version_id = %s AND region = %s ORDER BY created_at DESC",
                        (str(version_id), region or "")).fetchall()
    return [dict(r) for r in rows]


def _ask(sentence: str, png: bytes, model_name: str) -> dict:
    raw = llm.vision_completion(PROMPT.format(sentence=sentence), png, model=model_name, json_object=True,
                                max_tokens=700)
    answer = llm.parse_json_object(raw) or {}
    label = answer.get("label") if answer.get("label") in LABELS else "not_found"
    return {"label": label, "description": str(answer.get("description") or "").strip(),
            "rationale": str(answer.get("rationale") or "").strip()}


def judge_one(sentence: str, item: dict, sha256: str, model_name: str) -> dict:
    """The vision model's answer on one image evidence item; ``error`` instead when it failed."""
    selector = item.get("selector") or ""
    out = {"address": item["address"], "key": item.get("key"), "region": selector, "model": model_name}
    try:
        box = resolve.for_kind("image").box(_Pinned(sha256), selector)
        png, _w, _h = pixels.crop_png(sha256, box, MAX_SIDE)
        answer = _ask(sentence, png, model_name)
    except (AccessError, httpx.HTTPError, OSError, ValueError, KeyError) as exc:
        log.warning("vision judge failed on %s", item["address"], exc_info=True)
        return {**out, "error": f"{type(exc).__name__}: {exc}"}
    if answer["description"]:
        store(str(item["version_id"]), selector, model_name, answer["description"])
    return {**out, **answer}


def judge(sentence: str, items: list[dict], background: bool = False) -> list[dict]:
    """The vision model's answer on each image evidence item (``items`` as ``evidence.for_claims``
    gives them, keyed). Empty without a vision model."""
    name = model()
    if not name or not items:
        return []
    shas = _shas([str(i["version_id"]) for i in items])
    out = []
    for item in items:
        if background:
            llm_priority.yield_to_turns()
        sha = shas.get(str(item["version_id"]))
        out.append(judge_one(sentence, item, sha, name) if sha else
                   {"address": item["address"], "key": item.get("key"), "error": "version not found"})
    return out


class _Pinned:
    """The bit of a version :meth:`ImageResolver.box` reads (its sha256)."""

    def __init__(self, sha256: str) -> None:
        self.sha256 = sha256
