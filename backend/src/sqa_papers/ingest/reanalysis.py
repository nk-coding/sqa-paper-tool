"""Re-analyse a paper's current file (docs/develop/ingest.md, "Re-analysing a file").

For repairs, by an operator: ``sqa-papers reanalyse <paper>`` or ``POST /api/admin/papers/{id}/reanalyse``;
``sqa-papers reanalyse --partial`` queues one for every paper analysed without GROBID (``ingest.gaps``).
It queues an ``ingest_file`` job with ``reanalysis: true`` (``ingest.handlers``): the pipeline runs again
on the same bytes, the paper stays readable meanwhile, and the claim evidence of the file follows its
sentences into the new items (``writing.evidence_follow``); the job result counts what stayed, moved,
changed and was lost. Not a project capability: project members and agent tokens cannot start it (it
costs GROBID and Docling time and can send verified claims back to ``changed``).
"""

from __future__ import annotations

import uuid

from sqa_papers.jobs import enqueue

from .gaps import PARTIAL_SQL


class ReanalysisError(Exception):
    pass


def candidates(conn, ref: str) -> list[dict]:
    """Paper rows a CLI argument names: a paper id, or a ref (``doi:…``) that each project holding the
    paper has its own row of."""
    try:
        uuid.UUID(str(ref))
        where, arg = "id = %s", str(ref)
    except ValueError:
        where, arg = "lower(ref) = lower(%s)", str(ref).strip()
    return conn.execute(f"SELECT id, ref, project_id, state, current_file_id FROM papers WHERE {where} "
                        "ORDER BY created_at", (arg,)).fetchall()


def partial(conn) -> list[dict]:
    """Ready papers whose current analysis lacks GROBID's layers (``gaps.missing_layers``), oldest first."""
    return conn.execute(f"SELECT p.id, p.ref, p.project_id, p.state, p.current_file_id FROM papers p "
                        f"WHERE p.current_file_id IS NOT NULL AND {PARTIAL_SQL} ORDER BY p.updated_at, p.id"
                        ).fetchall()


def running(conn, file_id: str) -> dict | None:
    """A queued or running analysis of the file, if there is one."""
    return conn.execute("SELECT id, status FROM jobs WHERE kind = 'ingest_file' AND payload->>'file_id' = %s "
                        "AND status IN ('queued', 'running') ORDER BY id LIMIT 1", (str(file_id),)).fetchone()


def start(conn, paper_id: str) -> dict:
    """Queue a re-analysis of the paper's current file; an analysis of it already queued or running is
    answered instead of a second one. ``{job_id, paper_id, file_id, queued}``."""
    paper = conn.execute("SELECT id, current_file_id FROM papers WHERE id = %s", (str(paper_id),)).fetchone()
    if paper is None:
        raise ReanalysisError("paper not found")
    file_id = paper["current_file_id"]
    if file_id is None:
        raise ReanalysisError("the paper has no file to analyse")
    out = {"paper_id": str(paper["id"]), "file_id": str(file_id)}
    busy = running(conn, file_id)
    if busy is not None:
        return {**out, "job_id": busy["id"], "queued": False}
    job_id = enqueue("ingest_file", {"file_id": str(file_id), "reanalysis": True}, conn=conn)
    return {**out, "job_id": job_id, "queued": True}


def status(conn, job_id: int, *, rows: bool = False) -> dict | None:
    """A re-analysis job's state and, once done, its evidence counts (no text, no titles); ``rows``: also
    every evidence row that did not stay (claim id, key before and after, outcome) for the CLI."""
    row = conn.execute("SELECT id, status, attempts, error, result, payload FROM jobs WHERE id = %s "
                       "AND kind = 'ingest_file' AND (payload->>'reanalysis')::boolean", (job_id,)).fetchone()
    if row is None:
        return None
    evidence = (row["result"] or {}).get("evidence") or {}
    return {"job_id": row["id"], "status": row["status"], "attempts": row["attempts"], "error": row["error"],
            "file_id": row["payload"].get("file_id"),
            "evidence": {k: v for k, v in evidence.items() if rows or k != "rows"} or None,
            "items": (row["result"] or {}).get("items")}
