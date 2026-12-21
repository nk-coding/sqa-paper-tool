"""Finding the passages of a cited work (ADR 12 §6, docs/develop/ingest.md "Citations").

A member or an agent asks, from a citation marker of an analysed paper (the *citing* paper, its sentence
and the reference the marker names), which passages of the cited work back that sentence:

- ``request`` finds the cited work among the project's papers (``access.references``) or adds it by its
  DOI, else arXiv id, else title (only identifiers and titles leave the house), and stores a search.
  A work without an analysed PDF makes the search wait (``waiting``); ``wake`` queues it once the
  paper is analysed (``ingest.handlers`` calls it).
- The worker job ``cited_quotes`` runs *Suggest evidence*'s search restricted to the cited paper
  (``access.verify.search_candidates``) with the citing sentence (markers stripped) and, for a claim,
  its statement, then the same judge (``access.verify``): the passages it names (at most four, the
  judge's limit) are the result.
- For a claim they become **evidence proposals** (``evidence_proposals``: accepted = linked as evidence,
  dismissed ones are not proposed again); without one the result names the passages and the reader
  opens at the best. A search that had to wait notifies its requester (ADR 6, ``quotes.found``).

Internal principal like *Suggest evidence*: the job reads confidential papers; what an agent token gets
back goes through the excerpt caps (``access.tools``).
"""

from __future__ import annotations

import logging
import re

from psycopg.types.json import Jsonb

from .. import db, jobs, llm, llm_usage, papers, project_papers
from ..access import items, references, verify
from ..access.common import AccessError
from ..config import settings
from ..notify import record as notify
from . import claim_check, claims, evidence, refs

log = logging.getLogger(__name__)

JOB = "cited_quotes"
CANDIDATES = 12
_COLS = ("id, project_id, requested_by, citing_paper_id, sentence_key, ref_key, target_paper_id, claim_id, "
         "status, waited, result, error, created_at, finished_at")


def view(row: dict) -> dict:
    """A search as routes and tools return it."""
    return {"id": row["id"], "status": row["status"], "waited": row["waited"],
            "citing_paper_id": str(row["citing_paper_id"]), "sentence": row["sentence_key"],
            "reference": row["ref_key"], "paper_id": str(row["target_paper_id"]),
            "claim_id": str(row["claim_id"]) if row["claim_id"] else None,
            "result": row["result"], "error": row["error"],
            "created_at": row["created_at"].isoformat() if row["created_at"] else None,
            "finished_at": row["finished_at"].isoformat() if row["finished_at"] else None}


def get(conn, project_id: str, search_id: int) -> dict:
    row = conn.execute(f"SELECT {_COLS} FROM cited_quote_searches WHERE id = %s AND project_id = %s",
                       (int(search_id), str(project_id))).fetchone()
    if not row:
        raise AccessError("Quote search not found", "not_found", 404)
    return row


def _item(conn, file_id: str, key: str, kind: str) -> dict:
    item = items.get_item(conn, file_id, key)
    if item["kind"] != kind:
        raise AccessError(f"{key!r} is no {kind}", "invalid", 422)
    return item


def _identifier(ref: dict) -> tuple[str, str]:
    """What the add flow sends for a parsed reference: (identifier or title, title)."""
    title = (ref.get("title") or "").strip()
    raw = (ref.get("doi") or "").strip() or (f"arXiv:{ref['arxiv']}" if ref.get("arxiv") else "") or title
    if not raw:
        raise AccessError("The reference names no DOI, arXiv id or title to add it by", "invalid", 422)
    return raw, title


def _target(conn, who, project_id: str, ref: dict) -> tuple[dict, bool]:
    """The cited work as a project paper, added when the project has none (then True)."""
    hit = references.ProjectPapers(conn, project_id).match(ref)
    if hit:
        return papers.get(conn, hit["paper_id"]), False
    raw, title = _identifier(ref)
    added = project_papers.add(conn, project_id, raw, user_id=who.user_id, title=title,
                               source="agent" if who.is_external else "search", by_agent=who.is_external)
    refs.regenerate(conn, project_id)  # the managed sqa-refs.bib lists every project paper
    return added.row, not added.already


def _ready(paper: dict | None) -> bool:
    return bool(paper and paper.get("state") == "ready" and paper.get("current_file_id"))


def _queue(conn, search_id: int) -> None:
    job_id = jobs.enqueue(JOB, {"search_id": int(search_id)}, conn=conn)
    conn.execute("UPDATE cited_quote_searches SET status = 'running', job_id = %s WHERE id = %s",
                 (job_id, int(search_id)))


def request(conn, who, project_id: str, citing_paper_id: str, sentence_key: str, ref_key: str,
            claim_id: str | None = None) -> dict:
    """Start a search for what ``ref_key`` of the citing paper backs in ``sentence_key``: ``{search, paper,
    added}`` (the cited work as a project paper, and whether it was added now)."""
    citing = project_papers.get_for(conn, project_id, str(citing_paper_id))
    if not citing or not _ready(papers.get(conn, str(citing_paper_id))):
        raise AccessError("The citing paper is not an analysed paper of this project", "not_found", 404)
    file_id = str(papers.get(conn, str(citing_paper_id))["current_file_id"])
    _item(conn, file_id, sentence_key, "sentence")
    ref = _item(conn, file_id, ref_key, "reference")
    if claim_id:
        claims.claim_row(conn, project_id, claim_id)
    target, added = _target(conn, who, project_id, ref.get("data") or {"raw": ref.get("text")})
    if str(target["id"]) == str(citing_paper_id):
        raise AccessError("A paper does not cite itself here", "invalid", 422)
    ready = _ready(target)
    row = conn.execute(
        "INSERT INTO cited_quote_searches (project_id, requested_by, citing_paper_id, sentence_key, ref_key, "
        "target_paper_id, claim_id, status, waited) VALUES (%s, %s, %s, %s, %s, %s, %s, 'waiting', %s) "
        f"RETURNING {_COLS}",
        (str(project_id), who.user_id, str(citing_paper_id), sentence_key, ref_key, str(target["id"]),
         str(claim_id) if claim_id else None, not ready)).fetchone()
    if ready:
        _queue(conn, row["id"])
        row = get(conn, project_id, row["id"])
    return {"search": view(row), "paper": project_papers.get_for(conn, project_id, str(target["id"])),
            "added": added}


def wake(conn, paper_id: str) -> int:
    """The paper is analysed: queue the searches that waited for its PDF."""
    if not _ready(papers.get(conn, str(paper_id))):
        return 0
    rows = conn.execute("SELECT id FROM cited_quote_searches WHERE target_paper_id = %s "
                        "AND status = 'waiting'", (str(paper_id),)).fetchall()
    for r in rows:
        _queue(conn, r["id"])
    return len(rows)


_EMPTY_BRACKETS = re.compile(r"[\[(]\s*[,;]?\s*[\])]")


def without_markers(text: str, citations: list[dict]) -> str:
    """The sentence as the judge reads it: its citation markers cut out ("as [34] showed" → "as showed")."""
    out, at = [], 0
    for c in sorted(citations, key=lambda c: c["start"]):
        if c["start"] >= at:
            out.append(text[at:c["start"]])
            at = c["end"]
    out.append(text[at:])
    return " ".join(_EMPTY_BRACKETS.sub(" ", "".join(out)).split())


def _inputs(conn, s: dict) -> dict:
    """What the search compares: the cited paper's file, the citing sentence and the claim's statement."""
    target = papers.get(conn, str(s["target_paper_id"]))
    if not _ready(target):
        raise AccessError("The cited paper has no analysed PDF", "not_ready", 409)
    citing = papers.get(conn, str(s["citing_paper_id"]))
    sentence = items.get_item(conn, str(citing["current_file_id"]), s["sentence_key"])
    text = without_markers(sentence.get("text") or "", sentence.get("citations") or [])
    claim = claim_check.claim_text(conn, claims.claim_row(conn, str(s["project_id"]), str(s["claim_id"]))) \
        if s["claim_id"] else ""
    file_id = str(target["current_file_id"])
    query = f"{claim} {text}".strip()
    return {"target": target, "citing_ref": citing["ref"], "file_id": file_id, "sentence": text,
            "claim": claim, "candidates": verify.search_candidates(conn, file_id, query, k=CANDIDATES)}


def judge(inputs: dict) -> dict:
    """The judge's passages among the candidates (blocking model call): ``{label, rationale, passages}``."""
    cands = inputs["candidates"]
    if not cands:
        return {"label": "not_found", "rationale": "No passage of the cited paper matches the sentence.",
                "passages": []}
    claim = inputs["claim"]
    statement = inputs["sentence"] + (f"\n(The manuscript cites it for: {claim})" if claim else "")
    raw = llm.chat_completion(verify._prompt(statement, cands), model=settings.llm_model, json_object=True,
                              max_tokens=800)
    verdict = verify.parse_verdict(raw, {c["key"] for c in cands})
    by_key = {c["key"]: c for c in cands}
    backed = verdict["label"] in ("supported", "partially")
    page = lambda k: (by_key[k].get("locator") or {}).get("page")  # noqa: E731
    passages = [{"key": k, "score": by_key[k].get("score"), "page": page(k)}
                for k in (verdict["evidence"] if backed else [])]
    return {"label": verdict["label"], "rationale": verdict["rationale"], "passages": passages}


def _propose(conn, s: dict, found: dict, cited_from: str) -> int:
    """The found passages as evidence proposals of the claim (not those already linked or dismissed)."""
    cid, pid = str(s["claim_id"]), str(s["target_paper_id"])
    linked = {e.get("item_key") for e in evidence.for_claims(conn, [cid], with_text=False).get(cid, [])
              if e.get("type", "paper") == "paper" and str(e.get("paper_id")) == pid}
    n = 0
    for p in found["passages"]:
        if p["key"] in linked:
            continue
        cur = conn.execute(
            "INSERT INTO evidence_proposals (claim_id, paper_id, item_key, score, reason, cited_from, "
            "search_id) VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (claim_id, paper_id, item_key) DO NOTHING",
            (cid, pid, p["key"], p["score"], found["rationale"][:1000], cited_from, s["id"]))
        n += cur.rowcount
    return n


def _notify(conn, s: dict, found: dict, title: str) -> None:
    """A search that waited for the PDF tells its requester it ran (in-app; mail by their settings)."""
    keys = [p["key"] for p in found["passages"]]
    detail = {"name": title, "found": len(keys)}
    target = (notify.Target("claim", str(s["claim_id"]), text=title, detail=detail) if s["claim_id"] else
              notify.Target("paper", str(s["target_paper_id"]), text=title,
                            detail={**detail, "item": keys[0] if keys else None, "also": keys[1:]}))
    notify.record(conn, None, "quotes.found", str(s["project_id"]), target,
                  notify.hint(owner=s["requested_by"], watchers=False))


def _finish(search_id: int, found: dict | None, error: str | None = None) -> None:
    with db.connection() as conn:
        s = conn.execute(f"SELECT {_COLS} FROM cited_quote_searches WHERE id = %s", (search_id,)).fetchone()
        if not s:
            return
        conn.execute("UPDATE cited_quote_searches SET status = %s, result = %s, error = %s, "
                     "finished_at = now() WHERE id = %s",
                     ("failed" if error else "done", Jsonb(found) if found else None, error, search_id))
        if found is None:
            return
        target = papers.get(conn, str(s["target_paper_id"])) or {}
        if s["claim_id"]:
            citing = papers.get(conn, str(s["citing_paper_id"])) or {}
            if _propose(conn, s, found, f"{citing.get('ref', '')}#{s['sentence_key']}"):
                claims.changed(conn, str(s["project_id"]), str(s["claim_id"]))
        if s["waited"] and s["requested_by"]:
            _notify(conn, s, found, target.get("title") or target.get("ref") or "")


def run(search_id: int) -> dict:
    """Run a search now (the model call holds no pooled connection)."""
    with db.connection() as conn:
        s = conn.execute(f"SELECT {_COLS} FROM cited_quote_searches WHERE id = %s",
                         (int(search_id),)).fetchone()
        if not s or s["status"] in ("done", "failed"):
            return {"skipped": True}
        inputs = _inputs(conn, s)
    try:
        with llm_usage.attribute(s["project_id"], s["requested_by"], "cited_quotes"):
            found = judge(inputs)
    except Exception as exc:
        if jobs.last_attempt():
            _finish(int(search_id), None, f"{type(exc).__name__}: {exc}"[:300])
        raise
    _finish(int(search_id), found)
    return {"search_id": int(search_id), "passages": len(found["passages"])}


@jobs.handler(JOB, model="chat")
def run_job(payload: dict) -> dict:
    return run(int(payload["search_id"]))


def proposals_for(conn, claim_ids: list[str], *, with_text: bool) -> dict[str, list[dict]]:
    """Open (not dismissed) evidence proposals per claim: address, page, score, reason, where the citing
    sentence is; the passage's text for members (``with_text``)."""
    if not claim_ids:
        return {}
    rows = conn.execute(
        "SELECT ep.id, ep.claim_id, ep.paper_id, ep.item_key, ep.score, ep.reason, ep.cited_from, p.ref, "
        "p.title, i.text, i.locator FROM evidence_proposals ep JOIN papers p ON p.id = ep.paper_id "
        "LEFT JOIN items i ON i.file_id = p.current_file_id AND i.key = ep.item_key "
        "WHERE ep.claim_id = ANY(%s::uuid[]) AND ep.dismissed_at IS NULL "
        "ORDER BY ep.score DESC NULLS LAST, ep.id",
        ([str(c) for c in claim_ids],)).fetchall()
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(str(r["claim_id"]), []).append({
            "id": r["id"], "paper_id": str(r["paper_id"]), "paper_ref": r["ref"], "title": r["title"],
            "item_key": r["item_key"], "address": f"{r['ref']}#{r['item_key']}", "score": r["score"],
            "reason": r["reason"], "cited_from": r["cited_from"],
            "text": r["text"] if with_text else None, "locator": r["locator"]})
    return out


def dismiss(conn, project_id: str, claim_id: str, proposal_id: int) -> None:
    """Dismiss a proposal: it is not shown or proposed again."""
    claims.claim_row(conn, project_id, claim_id)
    cur = conn.execute("UPDATE evidence_proposals SET dismissed_at = now() WHERE id = %s AND claim_id = %s "
                       "AND dismissed_at IS NULL", (int(proposal_id), str(claim_id)))
    if not cur.rowcount:
        raise AccessError("Proposal not found", "not_found", 404)
    claims.changed(conn, project_id, claim_id)
