"""ADR 12 §2: citation markers for papers analysed before they were kept (worker job ``citations``).

Migration 039 queues one job per analysed paper with a reference list. The job runs GROBID's full text
again on the stored PDF and keeps only the citation markers (``grobid._Builder._markers``); items, keys,
chunks and claim evidence stay as they are. Sentence keys are positional, so each marker's sentence is
taken by key when its text is the stored one, else by identical text within its section; a reference
likewise by key, else by its text. A marker neither finds is skipped and counted. A paper GROBID cannot
read stays without markers (its readers fall back to the sentence-level ``cites`` links); an
unreachable GROBID fails the attempt and the worker tries again later.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

from psycopg.types.json import Jsonb

from .. import blobs, db, jobs
from . import grobid
from ._cfg import setting
from .model import Citation, Item
from .store import pg_safe, save_citations


def _finder(tei_items: list[Item], stored: list[dict], kind: str):
    """A function from a TEI item key of ``kind`` to the stored key it stands for, or None."""
    tei = {i.key: i for i in tei_items if i.kind == kind}
    by_key = {r["key"]: r for r in stored if r["kind"] == kind}
    by_text: dict[tuple, list[str]] = {}
    for r in stored:
        if r["kind"] == kind:
            scope = r["section_key"] if kind == "sentence" else None
            by_text.setdefault((scope, r["text"] or ""), []).append(r["key"])

    def find(key: str) -> str | None:
        item = tei.get(key)
        if item is None:
            return None
        text = pg_safe(item.text)
        if (row := by_key.get(key)) is not None and (row["text"] or "") == text:
            return key
        same = by_text.get((item.section_key if kind == "sentence" else None, text), [])
        return same[0] if len(same) == 1 else None

    return find


def map_citations(tei: grobid.TeiResult, stored: list[dict]) -> tuple[list[Citation], int]:
    """The TEI's markers on the stored sentences and references (rows: key, kind, text, section_key);
    returns them and how many found no stored sentence or reference."""
    sentence = _finder(tei.items, stored, "sentence")
    reference = _finder(tei.items, stored, "reference")
    out: list[Citation] = []
    skipped = 0
    for c in tei.citations:
        s, r = sentence(c.sentence_key), reference(c.ref_key)
        if s is None or r is None:
            skipped += 1
            continue
        out.append(dataclasses.replace(c, sentence_key=s, ref_key=r))
    return out, skipped


def backfill_file(file_id: str, tei: grobid.TeiResult) -> dict:
    """Write the markers of ``tei`` onto the stored analysis of ``file_id``; returns the counts."""
    with db.connection() as conn:
        stored = conn.execute(
            "SELECT id, key, kind, text, section_key FROM items WHERE file_id = %s "
            "AND kind IN ('sentence', 'reference')", (file_id,)).fetchall()
        citations, skipped = map_citations(tei, stored)
        written = save_citations(conn, file_id, citations, {r["key"]: r["id"] for r in stored})
        counts = {"markers": written, "unresolved": tei.unresolved_markers, "skipped": skipped,
                  "backfilled": True}
        conn.execute(
            "UPDATE papers SET metadata = jsonb_set(jsonb_set(coalesce(metadata, '{}'::jsonb), '{ingest}', "
            "coalesce(metadata->'ingest', '{}'::jsonb)), '{ingest,citations}', %s) "
            "WHERE current_file_id = %s", (Jsonb(counts), file_id))
    return counts


@jobs.handler("citations", deadline=900.0)
def citations_job(payload: dict) -> dict:
    """One file version's markers from a fresh GROBID run on its PDF."""
    file_id = str(payload["file_id"])
    with db.connection() as conn:
        row = conn.execute("SELECT sha256, status FROM paper_files WHERE id = %s", (file_id,)).fetchone()
    if row is None or row["status"] != "ready":
        return {"skipped": "not analysed"}
    url = setting("GROBID_URL", "http://localhost:8070")
    tei = grobid.parse_tei(grobid.process_fulltext(Path(blobs.path_for(row["sha256"])), url))
    return backfill_file(file_id, tei)
