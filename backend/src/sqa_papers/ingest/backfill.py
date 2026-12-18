"""``sqa-papers embed-missing``: vectors for passages that have none.

Papers analysed while ``EMBED_MODEL`` was off (or whose embedding run stopped early) keep their
chunks without vector; search then only has its keyword arms. This embeds exactly those chunks,
paper by paper, with the same robust client as ingest (:mod:`.embed`), and refreshes each paper's
``metadata.ingest.embedding`` summary so the Processing tab shows the new count. The worker job
``embed_missing`` does the same for one paper.
"""

from __future__ import annotations

import logging

from psycopg.types.json import Jsonb

from .. import db, jobs
from .embed import embed_texts, enabled, to_pgvector

log = logging.getLogger(__name__)


def _papers_missing(conn, paper_id: str | None) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT paper_id FROM chunks WHERE embedding IS NULL"
        + (" AND paper_id = %s" if paper_id else ""), (paper_id,) if paper_id else ()).fetchall()
    return [str(r["paper_id"]) for r in rows]


def _summary(conn, paper_id: str, stopped: str | None) -> None:
    row = conn.execute("SELECT count(*) AS total, count(embedding) AS embedded FROM chunks "
                       "WHERE paper_id = %s", (paper_id,)).fetchone()
    summary = {"embedded": row["embedded"], "total": row["total"], "failed": [], "backfilled": True}
    if stopped:
        summary["stopped"] = stopped
    conn.execute(
        "UPDATE papers SET metadata = jsonb_set(jsonb_set(coalesce(metadata, '{}'::jsonb), '{ingest}', "
        "coalesce(metadata->'ingest', '{}'::jsonb)), '{ingest,embedding}', %s) WHERE id = %s",
        (Jsonb(summary), paper_id))


def embed_paper(paper_id: str) -> tuple[int, int]:
    """Embed one paper's chunks without vector; returns (newly embedded, still missing)."""
    with db.connection() as conn:
        chunks = conn.execute("SELECT id, text FROM chunks WHERE paper_id = %s AND embedding IS NULL "
                              "ORDER BY id", (paper_id,)).fetchall()
    outcome = embed_texts([c["text"] for c in chunks])
    if outcome is None:
        return 0, len(chunks)
    done = 0
    with db.connection() as conn:
        for chunk, vec in zip(chunks, outcome.vectors, strict=True):
            if vec is not None:
                conn.execute("UPDATE chunks SET embedding = %s::vector WHERE id = %s",
                             (to_pgvector(vec), chunk["id"]))
                done += 1
        _summary(conn, paper_id, outcome.stopped)
    return done, len(chunks) - done


@jobs.handler("embed_missing", model="embed")
def embed_missing_job(payload: dict) -> dict:
    """One paper's passages without vector (queued by a project import whose archive was embedded with
    another model, projects/archive)."""
    if not enabled():
        return {"embedded": 0, "skipped": "EMBED_MODEL is not set"}
    done, missing = embed_paper(str(payload["paper_id"]))
    return {"embedded": done, "missing": missing}


def run(paper_id: str | None = None) -> int:
    """Backfill every paper (or one); returns the number of chunks that got a vector."""
    if not enabled():
        raise RuntimeError("EMBED_MODEL is not set: there is nothing to embed with")
    with db.connection() as conn:
        papers = _papers_missing(conn, paper_id)
    total = 0
    for n, pid in enumerate(papers, 1):
        done, missing = embed_paper(pid)
        total += done
        log.info("paper %s (%d/%d): %d passages embedded, %d still without vector", pid, n, len(papers), done,
                 missing)
    return total
