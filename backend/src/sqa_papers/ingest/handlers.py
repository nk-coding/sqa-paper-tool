"""Job handlers: `ingest_file` (analyse a PDF version) and `describe_figures`.

States: paper_files.status queued → processing → ready|failed; papers.state follows the
current file (processing → ready|failed). The analysis itself runs outside any
transaction; results and status land in one transaction.

Byte-identical files share their analysis (ADR 3 §2): when a file with the same sha256 was analysed
before (in any project), its items, links, chunks and embeddings are copied to the new file version
instead of running the pipeline again. That reveals nothing: the uploader holds the same bytes. The
paper row's metadata is never taken from the other file's paper: GROBID reads the header (title,
authors, …) off the new file itself (``pipeline.read_header``, about a second), and it fills only what the
row's own project has not entered, as after a full run.

A **re-analysis** (payload ``reanalysis: true``, ``ingest.reanalysis``) runs the pipeline on a file that
is analysed already: no reuse of a twin (whose analysis may be the thin one being repaired), the paper
stays ``ready`` and readable until the new items replace the old in one transaction, and a failed run
keeps the old analysis. Whenever a file's items are replaced, its claim evidence follows its sentences
in that transaction (``writing.evidence_follow``); the job result reports what moved and what was lost.

An **unreachable GROBID** (refused, gone mid-request, busy) is usually back within a minute (a killed
container restarts): before the job's last attempt that fails the job, which the worker retries with
backoff, and the paper stays as it is; the last attempt waits up to ``GROBID_WAIT`` for GROBID, then
analyses without it. Such a paper is ``ready`` but partial (no sections, references or citations), and
says so (``ingest.gaps``); ``sqa-papers reanalyse --partial`` repairs them once GROBID is back.
"""

from __future__ import annotations

import logging
from pathlib import Path

from psycopg.types.json import Jsonb

from sqa_papers import blobs, db
from sqa_papers.jobs import enqueue, handler, last_attempt

from . import describe, pipeline
from ._cfg import setting
from .grobid import GrobidUnavailable
from .model import Analysis, Header
from .store import pg_safe, save_analysis

# Docling on CPU and a model call per figure take long on a big paper: past this the worker gives up
# on the job (jobs.handler deadline) and the retry starts over.
DEADLINE = 3 * 3600.0
# The last attempt waits this long for an unreachable GROBID; one killed for memory took about a minute
# to restart and load its models.
GROBID_WAIT = 180.0

log = logging.getLogger(__name__)


def _load_file(file_id: str, reanalysis: bool = False) -> dict:
    with db.connection() as conn:
        row = conn.execute(
            "SELECT f.id, f.paper_id, f.sha256, p.current_file_id FROM paper_files f "
            "JOIN papers p ON p.id = f.paper_id WHERE f.id = %s",
            (file_id,),
        ).fetchone()
        if row is None:
            raise LookupError(f"paper file {file_id} not found")
        if reanalysis:  # the old analysis stays readable until the new one replaces it
            return row
        conn.execute("UPDATE paper_files SET status = 'processing', error = NULL WHERE id = %s", (file_id,))
        if row["current_file_id"] in (None, row["id"]):
            conn.execute(
                "UPDATE papers SET state = 'processing', updated_at = now() WHERE id = %s", (row["paper_id"],)
            )
    return row


def _refresh_bibliographies(conn, paper_id) -> None:
    """The paper may have its first metadata now: rewrite sqa-refs.bib of the projects holding it."""
    from ..writing import refs  # lazy: the worker loads ingest without the writing side

    rows = conn.execute("SELECT pp.project_id FROM project_papers pp JOIN projects p ON p.id = pp.project_id "
                        "WHERE pp.paper_id = %s AND p.manuscript", (paper_id,)).fetchall()
    for row in rows:
        refs.regenerate(conn, str(row["project_id"]))


def _analysed(conn, paper_id) -> None:
    """The paper has its analysis: bibliographies list its metadata, waiting quote searches run
    (ADR 12 §6)."""
    from ..writing import cited_quotes  # lazy, as above

    _refresh_bibliographies(conn, paper_id)
    cited_quotes.wake(conn, str(paper_id))


def _fill_metadata(conn, paper_id, h: Header) -> None:
    """Fill only what the paper row does not know yet (resolved metadata wins)."""
    conn.execute(
        """UPDATE papers SET
             title = coalesce(nullif(title, ''), %s, title),
             authors = coalesce(nullif(authors, '[]'::jsonb), %s, authors),
             year = coalesce(year, %s), venue = coalesce(nullif(venue, ''), %s),
             abstract = coalesce(nullif(abstract, ''), %s), updated_at = now()
           WHERE id = %s""",
        (
            pg_safe(h.title),
            Jsonb(pg_safe(h.authors)) if h.authors else None,
            h.year,
            pg_safe(h.venue),
            pg_safe(h.abstract),
            paper_id,
        ),
    )
    _suggest_identifiers(conn, paper_id, h.doi, h.arxiv_id)
    # Provenance: GROBID fills only what nobody set; existing sources (right side of ||) win.
    filled = {
        "title": h.title,
        "authors": h.authors,
        "year": h.year,
        "venue": h.venue,
        "abstract": h.abstract,
    }
    grobid = {k: "grobid" for k, v in filled.items() if v}
    if grobid:
        conn.execute(
            """UPDATE papers SET metadata = jsonb_set(coalesce(metadata, '{}'::jsonb), '{sources}',
                 %s::jsonb || coalesce(metadata->'sources', '{}'::jsonb))
               WHERE id = %s""",
            (Jsonb(grobid), paper_id),
        )


def _suggest_identifiers(conn, paper_id, doi: str | None, arxiv_id: str | None) -> None:
    """A DOI / arXiv id in the PDF header is only a suggestion (ADR 3 §2): it never fills ``doi`` /
    ``arxiv_id``, so it neither names the paper nor makes an upload start open. Placeholders dropped."""
    from sqa_papers.identifiers import is_placeholder_doi

    found = {k: v for k, v in (("doi", doi), ("arxiv", arxiv_id)) if v}
    if found.get("doi") and is_placeholder_doi(found["doi"]):
        del found["doi"]
    if found:
        conn.execute(
            "UPDATE papers SET metadata = jsonb_set(coalesce(metadata, '{}'::jsonb), '{suggested}', "
            "%s::jsonb || coalesce(metadata->'suggested', '{}'::jsonb)) WHERE id = %s",
            (Jsonb(found), paper_id))


def _mark_failed(file_id: str, paper_id, error: str, reanalysis: bool = False) -> None:
    with db.connection() as conn:
        if reanalysis:  # the old analysis is still there and still right
            conn.execute("UPDATE paper_files SET error = %s WHERE id = %s", (error[:2000], file_id))
            return
        conn.execute(
            "UPDATE paper_files SET status = 'failed', error = %s WHERE id = %s", (error[:2000], file_id)
        )
        conn.execute(
            "UPDATE papers SET state = 'failed', updated_at = now() "
            "WHERE id = %s AND (current_file_id IS NULL OR current_file_id = %s)",
            (paper_id, file_id),
        )


def _ingest_meta(analysis: Analysis) -> dict:
    meta: dict = {"sources": analysis.sources, "warnings": analysis.warnings}
    if "grobid" in analysis.sources:  # how many markers name a reference, how many GROBID left unlinked
        meta["citations"] = {"markers": len(analysis.citations), "unresolved": analysis.unresolved_markers}
    if analysis.embedding is not None:
        meta["embedding"] = analysis.embedding
    return meta


def _analysed_twin(conn, file_id: str, sha256: str) -> dict | None:
    """An analysed file version with the same bytes (oldest first), with its analysis facts."""
    return conn.execute(
        "SELECT f.id, f.page_count, p.metadata->'ingest' AS ingest FROM paper_files f "
        "JOIN papers p ON p.id = f.paper_id WHERE f.sha256 = %s AND f.id <> %s AND f.status = 'ready' "
        "AND EXISTS (SELECT 1 FROM items i WHERE i.file_id = f.id) ORDER BY f.processed_at, f.id LIMIT 1",
        (sha256, file_id)).fetchone()


def _follow():
    """``writing.evidence_follow``: every replacement of a file's items reads the cited items before
    (``cited``) and lets the evidence follow its sentences after (``follow``), in one transaction."""
    from ..writing import evidence_follow  # lazy: the worker loads ingest without the writing side

    return evidence_follow


def _own_header(row: dict) -> Header:
    """What GROBID reads off this file's first page; not asked when the paper row lacks nothing."""
    with db.connection() as conn:
        lacks = conn.execute(
            "SELECT coalesce(title, '') = '' OR coalesce(authors, '[]'::jsonb) = '[]'::jsonb OR year IS NULL "
            "OR coalesce(venue, '') = '' OR coalesce(abstract, '') = '' AS lacks FROM papers WHERE id = %s",
            (row["paper_id"],)).fetchone()["lacks"]
    if not lacks:
        return Header()
    return pipeline.read_header(Path(blobs.path_for(row["sha256"])), retry=not last_attempt(),
                                wait=GROBID_WAIT)


def reuse_analysis(file_id: str, row: dict) -> dict | None:
    """Copy the analysis of a byte-identical file to ``file_id``; None when there is none. An unreachable
    GROBID (for the header) raises before anything is written, and the worker retries the job."""
    with db.connection() as conn:
        if _analysed_twin(conn, file_id, row["sha256"]) is None:
            return None
    header = _own_header(row)
    with db.connection() as conn:
        twin = _analysed_twin(conn, file_id, row["sha256"])
        if twin is None:  # deleted meanwhile
            return None
        prior = _follow().cited(conn, file_id)
        items = conn.execute("SELECT sqa_copy_file_analysis(%s, %s, %s) AS n",
                             (twin["id"], file_id, row["paper_id"])).fetchone()["n"]
        followed = _follow().follow(conn, file_id, prior)
        conn.execute("UPDATE paper_files SET status = 'ready', page_count = %s, processed_at = now(), "
                     "error = NULL WHERE id = %s", (twin["page_count"], file_id))
        conn.execute(
            "UPDATE papers SET state = 'ready', current_file_id = coalesce(current_file_id, %s), "
            "metadata = coalesce(metadata, '{}'::jsonb) || %s, updated_at = now() "
            "WHERE id = %s AND (current_file_id IS NULL OR current_file_id = %s)",
            (file_id, Jsonb({"ingest": {**(twin["ingest"] or {}), "reused": True}}), row["paper_id"],
             file_id))
        _fill_metadata(conn, row["paper_id"], header)
        _analysed(conn, row["paper_id"])
        if setting("LLM_VISION_MODEL"):
            enqueue("describe_figures", {"file_id": file_id}, conn=conn)
    return {"reused_from": str(twin["id"]), "items": items, "evidence": _summary(followed)}


@handler("ingest_file", model="embed", deadline=DEADLINE)
def ingest_file(payload: dict) -> dict:
    file_id = str(payload["file_id"])
    again = bool(payload.get("reanalysis"))
    row = _load_file(file_id, again)
    reused = None if again else reuse_analysis(file_id, row)
    if reused is not None:
        return reused
    try:
        analysis = pipeline.analyse(Path(blobs.path_for(row["sha256"])), grobid_retry=not last_attempt(),
                                    grobid_wait=GROBID_WAIT)
    except GrobidUnavailable:  # not the last attempt: the worker retries the job, the paper waits as it is
        raise
    except Exception as exc:
        _mark_failed(file_id, row["paper_id"], f"{type(exc).__name__}: {exc}", again)
        raise
    with db.connection() as conn:
        prior = _follow().cited(conn, file_id)
        save_analysis(conn, row["paper_id"], file_id, analysis)
        followed = _follow().follow(conn, file_id, prior)
        conn.execute(
            "UPDATE paper_files SET status = 'ready', page_count = %s, processed_at = now(), "
            "error = NULL WHERE id = %s",
            (analysis.page_count, file_id),
        )
        conn.execute(
            "UPDATE papers SET state = 'ready', current_file_id = coalesce(current_file_id, %s), "
            "metadata = coalesce(metadata, '{}'::jsonb) || %s, updated_at = now() "
            "WHERE id = %s AND (current_file_id IS NULL OR current_file_id = %s)",
            (
                file_id,
                Jsonb({"ingest": _ingest_meta(analysis)}),
                row["paper_id"],
                file_id,
            ),
        )
        _fill_metadata(conn, row["paper_id"], analysis.header)
        _analysed(conn, row["paper_id"])
        if setting("LLM_VISION_MODEL"):
            enqueue("describe_figures", {"file_id": file_id}, conn=conn)
    counts: dict[str, int] = {}
    for item in analysis.items:
        counts[item.kind] = counts.get(item.kind, 0) + 1
    return {
        "items": counts,
        "chunks": len(analysis.chunks),
        "sources": analysis.sources,
        "warnings": analysis.warnings,
        "embedding": analysis.embedding,
        "evidence": _summary(followed),
    }


def _summary(followed: dict) -> dict:
    """The evidence report of a job result: counts, and the rows that did not stay where they were."""
    return {**followed, "rows": [r for r in followed["rows"] if r["outcome"] != "unchanged"]}


@handler("describe_figures", model="vision", deadline=DEADLINE)
def describe_figures(payload: dict) -> dict:
    file_id = str(payload["file_id"])
    with db.connection() as conn:
        f = conn.execute("SELECT sha256 FROM paper_files WHERE id = %s", (file_id,)).fetchone()
        figures = conn.execute(
            "SELECT id, text, locator FROM items WHERE file_id = %s AND kind = 'figure' "
            "AND locator IS NOT NULL AND NOT coalesce(data ? 'description', false) ORDER BY ordinal",
            (file_id,),
        ).fetchall()
    if f is None:
        return {"described": 0}
    pdf = Path(blobs.path_for(f["sha256"]))
    done = 0
    for fig in figures:
        rects = fig["locator"].get("rects") or []
        if not rects:
            continue
        box = [
            min(r[0] for r in rects),
            min(r[1] for r in rects),
            max(r[2] for r in rects),
            max(r[3] for r in rects),
        ]
        text = describe.describe(pdf, fig["locator"]["page"], box, fig["text"] or "")
        if text:
            with db.connection() as conn:
                conn.execute(
                    "UPDATE items SET data = coalesce(data, '{}'::jsonb) || %s WHERE id = %s",
                    (
                        Jsonb({"description": text, "description_model": setting("LLM_VISION_MODEL")}),
                        fig["id"],
                    ),
                )
            done += 1
    return {"described": done, "figures": len(figures)}
