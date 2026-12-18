"""Claim verification against one paper.

1. Retrieve candidate sentences inside the paper (hybrid search, see :mod:`.search`).
2. An LLM judge returns strict JSON ``{label, evidence: [sentence keys], rationale}`` with
   ``label`` in supported | partially | refuted | not_found.
3. Code checks the verdict: evidence keys must be candidates (invented ones are dropped;
   a positive verdict without valid evidence becomes ``not_found``), and every number in the
   claim must occur in the evidence (mpa's mechanical number check) — otherwise a
   ``supported`` is downgraded to ``partially`` with the missing values named.

The external call waits up to ``VERIFY_WAIT_SECONDS``; slower runs continue in a thread
and are finished on their ``jobs`` row, which ``verify_status`` reads.
"""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from psycopg.types.json import Jsonb

from .. import db, jobs, llm, llm_priority
from ..config import settings
from . import search
from .common import address, deep_link, jsonable

log = logging.getLogger(__name__)

LABELS = ("supported", "partially", "refuted", "not_found")
MAX_CHECKED = 400
_NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:[.,]\d+)*(?:\s?%)?")
_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="verify")

SYSTEM_PROMPT = """VERIFY_JUDGE
You check whether a scientific paper supports a claim. You get the claim and numbered
candidate sentences from the paper. Use ONLY these sentences, no outside knowledge.
Answer with one JSON object and nothing else:
{"label": "supported" | "partially" | "refuted" | "not_found",
 "evidence": ["<sentence key>", ...],
 "rationale": "<one or two sentences>"}
- supported: the sentences state the claim (paraphrase is fine; numbers must match).
- partially: some parts are stated, others missing or weaker/narrower.
- refuted: the sentences contradict the claim.
- not_found: the sentences do not address the claim. Do not guess.
Evidence must be keys exactly as given in brackets, at most 4."""


def numbers(text: str) -> set[str]:
    """Numbers in a text, normalised (``1,5`` → ``1.5``, thousands separators dropped)."""
    out = set()
    for raw in _NUMBER.findall(text or ""):
        value = raw.replace(" ", "").rstrip("%")
        if re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+", value):
            value = value.replace(",", "")
        out.add(value.replace(",", ".").lstrip("+"))
    return out


def missing_numbers(claim: str, evidence_text: str) -> list[str]:
    """Numbers of the claim that do not occur in the evidence (years and citation markers aside)."""
    have = numbers(evidence_text)
    return sorted(n for n in numbers(claim) if n not in have and not re.fullmatch(r"(19|20)\d\d", n))


def parse_verdict(raw: str, candidate_keys: set[str]) -> dict:
    """Validated verdict from a model answer; malformed answers become ``not_found``."""
    data = llm.parse_json_object(raw) or {}
    label = str(data.get("label", "")).strip().lower().replace(" ", "_")
    if label not in LABELS:
        label = "not_found"
    evidence = [str(k).strip("[] ") for k in (data.get("evidence") or []) if isinstance(k, (str, int))]
    valid = [k for k in evidence if k in candidate_keys][:4]
    dropped = [k for k in evidence if k not in candidate_keys]
    verdict = {"label": label, "evidence": valid, "rationale": str(data.get("rationale") or "")[:1000]}
    checked = " ".join(str(data.get("checked") or "").split())[:MAX_CHECKED]
    if checked:  # the part of the claim the judge says it checked (the link checker asks for it)
        verdict["checked"] = checked
    if dropped:
        verdict["dropped_evidence"] = dropped
    if label in ("supported", "partially", "refuted") and not valid:
        verdict.update(label="not_found", rationale="The judge cited no valid evidence sentence.")
    return verdict


def apply_number_check(verdict: dict, claim: str, evidence_text: str) -> dict:
    if verdict["label"] != "supported":
        return verdict
    missing = missing_numbers(claim, evidence_text)
    if missing:
        note = f" Not found in the evidence: {', '.join(missing)}."
        verdict = {**verdict, "label": "partially", "missing_numbers": missing,
                   "rationale": (verdict["rationale"] + note).strip()}
    return verdict


def _prompt(claim: str, candidates: list[dict]) -> list[dict]:
    lines = [f"[{c['key']}] (p. {(c.get('locator') or {}).get('page', '?')}) {c['text']}" for c in candidates]
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"CLAIM: {claim}\n\nCANDIDATES:\n" + "\n".join(lines)},
    ]


def search_candidates(conn, file_id: str, claim: str, k: int = 12) -> list[dict]:
    """The sentences of the file the judge compares ``claim`` with (hybrid search)."""
    return search.search_file(conn, file_id, claim, k=k)


def verify(paper: dict, file_id: str, claim: str, k: int = 12, project_id: str | None = None,
           candidates: list[dict] | None = None) -> dict:
    """Full verification of ``claim`` against the paper's current file (blocking). ``candidates``
    (from :func:`search_candidates`) skips the search when the caller already ran it."""
    if candidates is None:
        with db.connection() as conn:
            candidates = search.search_file(conn, file_id, claim, k=k)
    if not candidates:
        return _result(paper, claim, {"label": "not_found", "evidence": [],
                                      "rationale": "No sentence of the paper matches the claim's terms."}, [],
                       project_id)
    by_key = {c["key"]: c for c in candidates}
    raw = llm.chat_completion(_prompt(claim, candidates), model=settings.llm_model, json_object=True,
                              max_tokens=800)
    verdict = parse_verdict(raw, set(by_key))
    evidence = [by_key[k] for k in verdict["evidence"]]
    verdict = apply_number_check(verdict, claim, " ".join(e["text"] or "" for e in evidence))
    return _result(paper, claim, verdict, evidence, project_id)


def _result(paper: dict, claim: str, verdict: dict, evidence: list[dict],
            project_id: str | None = None) -> dict:
    return jsonable({
        "paper": paper["ref"],
        "claim": claim,
        **verdict,
        "evidence": [
            {"key": e["key"], "address": address(paper["ref"], e["key"]), "quote": e["text"],
             "page": (e.get("locator") or {}).get("page"), "rects": (e.get("locator") or {}).get("rects"),
             "section": e.get("section_key"), "link": deep_link(paper["id"], e["key"], project_id)}
            for e in evidence
        ],
    })


def _start_job(payload: dict) -> int:
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO jobs (kind, payload, status, attempts, locked_at) "
            "VALUES ('verify_claim', %s, 'running', 1, now()) RETURNING id",
            (Jsonb(payload),),
        ).fetchone()["id"]


def _run_and_store(job_id: int, paper: dict, file_id: str, claim: str, project_id: str | None) -> dict:
    try:
        result = verify(paper, file_id, claim, project_id=project_id)
    except Exception as exc:  # noqa: BLE001 - recorded on the job row
        log.exception("verify job %s failed", job_id)
        jobs.fail(job_id, jobs.MAX_ATTEMPTS, f"{type(exc).__name__}: {exc}")
        raise
    jobs.complete(job_id, result)
    return result


def verify_or_job(paper: dict, file_id: str, claim: str, wait: float | None = None,
                  user_id: str | None = None, project_id: str | None = None) -> dict:
    """Verdict if ready within ``wait`` seconds, else ``{"job_id", "status": "running"}``.

    ``user_id`` is stored on the job so only that user can read it back (:func:`job_status`);
    ``project_id`` (the token's project) makes the evidence links point into its reader."""
    payload = {"paper_id": str(paper["id"]), "file_id": file_id, "claim": claim,
               "user_id": str(user_id) if user_id else None, "project_id": project_id}
    job_id = _start_job(payload)
    future = _POOL.submit(_run_and_store, job_id, dict(paper), file_id, claim, project_id)
    try:
        timeout = settings.verify_wait_seconds if wait is None else wait
        return {**future.result(timeout=timeout), "job_id": job_id}
    except FutureTimeout:
        return {"job_id": job_id, "status": "running",
                "hint": "Verification takes longer; call verify_status with this job_id."}


def job_status(job_id: int, paper_visible, user_id: str | None) -> dict:
    """State of a verify job of ``user_id``; ``paper_visible(paper_id)`` re-checks access.

    Jobs of other users (ids are sequential) and jobs without an owner look ``unknown``."""
    row = jobs.get(job_id)
    payload = (row or {}).get("payload") or {}
    if (not row or row["kind"] != "verify_claim" or not user_id
            or str(payload.get("user_id") or "") != str(user_id)
            or not paper_visible(payload.get("paper_id"))):
        return {"job_id": job_id, "status": "unknown"}
    if row["status"] == "done":
        return {**(row["result"] or {}), "job_id": job_id, "status": "done",
                "paper_id": payload.get("paper_id")}
    return jsonable({"job_id": job_id, "status": row["status"], "error": row["error"]})


@jobs.handler("verify_claim", model="chat")
def _handle(payload: dict) -> dict:
    """Worker path for queued verify jobs (e.g. batch checks from the chat in M4)."""
    llm_priority.yield_to_turns()  # background work: a streaming chat turn goes first
    with db.connection() as conn:
        paper = conn.execute("SELECT id, ref FROM papers WHERE id = %s", (payload["paper_id"],)).fetchone()
    return verify(paper, payload["file_id"], payload["claim"], project_id=payload.get("project_id"))
