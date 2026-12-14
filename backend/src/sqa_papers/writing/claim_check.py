"""Verify a claim and suggest evidence for it, reusing the access layer's verification and search.

Internal use (signed-in members): confidential papers allowed, no excerpt caps, no budget —
the same principal as the built-in chat. External agents never reach these functions.

Verdict mapping per paper (``access.verify``): supported → supported, partially → partial,
refuted → contradicted, not_found → unsupported. The claim's status is the best per-paper
verdict (supported > partial > contradicted > unsupported). Mechanical checks on top:
every number of the claim must occur in the attached evidence (else supported → partial), and
cite keys without a paper of the project are named in the verdict.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from psycopg.types.json import Jsonb

from .. import db, papers
from ..access import search, verify
from ..llm_mock import overlap
from . import anchored, claims, evidence, latex, refs

log = logging.getLogger(__name__)

MAX_PAPERS = 8
_MAP = {"supported": "supported", "partially": "partial", "refuted": "contradicted",
        "not_found": "unsupported"}
_RANK = ("supported", "partial", "contradicted", "unsupported")


def claim_text(conn, row: dict) -> str:
    quote = anchored.resolve(conn, str(row["anchor_id"])).get("quote") or ""
    return latex.strip_cites(quote)


def _targets(conn, project_id: str, row: dict) -> tuple[list[dict], list[str], str]:
    """(ready papers to check, cite keys without a paper, attached evidence text)."""
    keyed = refs.keys_to_papers(conn, project_id, list(row["cite_keys"] or []))
    attached = evidence.for_claims(conn, [str(row["id"])]).get(str(row["id"]), [])
    ids = list(dict.fromkeys([str(e["paper_id"]) for e in attached if e.get("type") != "source"]
                             + list(keyed.values())))
    found = [p for p in (papers.get(conn, i) for i in ids[:MAX_PAPERS]) if p]
    ready = [p for p in found if p["state"] == "ready" and p.get("current_file_id")]
    unresolved = [k for k in row["cite_keys"] or [] if k not in keyed]
    return ready, unresolved, " ".join(e.get("text") or "" for e in attached)


def _aggregate(results: list[dict], text: str, attached_text: str) -> str:
    labels = [_MAP.get(r.get("label"), "unsupported") for r in results]
    status = min(labels, key=_RANK.index) if labels else "error"
    if status == "supported" and attached_text and verify.missing_numbers(text, attached_text):
        status = "partial"
    return status


def run(project_id: str, claim_id: str) -> dict:
    """Verify a claim now (blocking LLM calls run without a pooled connection held)."""
    with db.connection() as conn:
        row = claims.claim_row(conn, project_id, claim_id)
        text = claim_text(conn, row)
        targets, unresolved, attached_text = _targets(conn, project_id, row)
    results, error = [], None
    for paper in targets if text else []:
        try:
            results.append(verify.verify(dict(paper), str(paper["current_file_id"]), text))
        except Exception as exc:  # noqa: BLE001 - recorded on the claim
            log.warning("claim verification failed for %s", paper["ref"], exc_info=True)
            error = f"{type(exc).__name__}: {exc}"
    status = "error" if error and not results else _aggregate(results, text, attached_text)
    verdict = {"claim": text, "checked_at": datetime.now(UTC).isoformat(), "papers": results,
               "unresolved_keys": unresolved,
               "missing_numbers": verify.missing_numbers(text, attached_text) if attached_text else [],
               "error": error or (None if targets else "no analysed paper is cited or attached")}
    with db.connection() as conn:
        conn.execute("UPDATE claims SET status = %s, verdict = %s, verified_at = now(), updated_at = now() "
                     "WHERE id = %s", (status, Jsonb(verdict), str(claim_id)))
        claims.changed(conn, project_id, claim_id)
        return claims.get_claim(conn, project_id, claim_id)


def _candidates(conn, project_id: str, row: dict) -> list[dict]:
    keyed = refs.keys_to_papers(conn, project_id, list(row["cite_keys"] or []))
    ids = list(keyed.values()) or refs.scope_paper_ids(conn, project_id)
    found = (papers.get(conn, i) for i in dict.fromkeys(ids))
    return [p for p in found if p and p["state"] == "ready" and p.get("current_file_id")]


def suggest(project_id: str, claim_id: str, k: int = 8) -> list[dict]:
    """Evidence candidates: hybrid search in the cited papers (free claims: all the project's papers)."""
    with db.connection() as conn:
        row = claims.claim_row(conn, project_id, claim_id)
        query = claim_text(conn, row)
        targets = _candidates(conn, project_id, row)
        if not query or not targets:
            return []
        by_id = {str(p["id"]): p for p in targets}
        if len(targets) <= 4:
            hits = [{**h, "paper_id": pid} for pid, p in by_id.items()
                    for h in search.search_file(conn, str(p["current_file_id"]), query, k=k)]
        else:
            hits = search.search_papers(conn, list(by_id), query, k=k * 2)
    out = []
    for h in hits:
        paper = by_id[str(h["paper_id"])]
        score = h.get("score")
        if score is None:
            score = round(overlap(query, h.get("text") or ""), 4)
        out.append({"paper_id": str(paper["id"]), "paper_ref": paper["ref"], "title": paper.get("title"),
                    "item_key": h["key"], "address": f"{paper['ref']}#{h['key']}", "text": h.get("text"),
                    "score": score, "locator": h.get("locator")})
    out.sort(key=lambda x: -(x["score"] or 0))
    return out[:k]
