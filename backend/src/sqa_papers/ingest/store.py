"""Write an `Analysis` for one file version, replacing whatever that file had before.

Runs on the caller's connection so the caller decides the transaction (handlers.py
wraps it together with the status updates).
"""

from __future__ import annotations

import re

from psycopg.types.json import Jsonb

from .embed import to_pgvector
from .model import Analysis, Citation

_ITEM_SQL = """
INSERT INTO items (file_id, paper_id, kind, key, parent_id, ordinal, label, text, locator, data, section_key)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
"""


# PostgreSQL text and jsonb are UTF-8: they hold neither a NUL character nor an unpaired UTF-16
# surrogate, and some PDFs' text layers contain both -- a surrogate where a font's encoding maps a
# glyph to half a pair. psycopg then raises while encoding the statement ("'utf-8' codec can't encode
# characters ...: surrogates not allowed"), which failed the whole ingest job and left the paper in
# `processing` for good, because nothing re-ingests it.
#
# Same rule as ``access.audit.clean_text`` (docs/develop/agent-api.md): NUL dropped, a lone surrogate
# replaced rather than dropped, so the text keeps its length and an item's offsets still line up.
# Kept here rather than shared because that one also caps every string at 300 characters, which a
# paper's text layer must not be.
_SURROGATE = re.compile("[\ud800-\udfff]")


def pg_safe(value):
    """``value`` without the characters PostgreSQL text/jsonb cannot hold (strings, nested data).

    The one place every item label, item text, chunk text, jsonb payload and header field of an
    analysis passes through, so a paper whose text layer carries such a character is stored intact
    apart from it instead of not being stored at all."""
    if isinstance(value, str):
        return _SURROGATE.sub("�", value.replace("\x00", ""))
    if isinstance(value, dict):  # jsonb keys are text as well
        return {pg_safe(k): pg_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [pg_safe(v) for v in value]
    return value


def save_citations(conn, file_id, citations: list[Citation], ids: dict[str, int]) -> int:
    """Replace the file's citation markers (ADR 12 §1); markers whose sentence or reference is not
    among ``ids`` (key → item id) are left out. Returns how many were written."""
    rows = [
        (file_id, ids[c.sentence_key], ids[c.ref_key], pg_safe(c.marker), c.start, c.end,
         Jsonb(c.locator()) if c.locator() else None)
        for c in citations if c.sentence_key in ids and c.ref_key in ids
    ]
    with conn.cursor() as cur:
        cur.execute("DELETE FROM item_citations WHERE file_id = %s", (file_id,))
        cur.executemany(
            "INSERT INTO item_citations (file_id, sentence_id, ref_id, marker, start_offset, end_offset, "
            "locator) VALUES (%s, %s, %s, %s, %s, %s, %s)", rows)
    return len(rows)


def save_analysis(conn, paper_id, file_id, analysis: Analysis) -> dict[str, int]:
    """Insert items, links, citation markers and chunks; returns key → item id."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM chunks WHERE file_id = %s", (file_id,))
        cur.execute("DELETE FROM items WHERE file_id = %s", (file_id,))
        ids: dict[str, int] = {}
        for item in analysis.items:  # parents always precede children in document order
            locator = item.locator()
            cur.execute(
                _ITEM_SQL,
                (
                    file_id,
                    paper_id,
                    item.kind,
                    item.key,
                    ids.get(item.parent_key or ""),
                    item.ordinal,
                    pg_safe(item.label),
                    pg_safe(item.text),
                    Jsonb(locator) if locator else None,
                    Jsonb(pg_safe(item.data)) if item.data else None,
                    item.section_key,
                ),
            )
            ids[item.key] = _id(cur)
        links = {
            (ids[link.src_key], ids[link.dst_key], link.kind)
            for link in analysis.links
            if link.src_key in ids and link.dst_key in ids
        }
        if links:
            cur.executemany(
                "INSERT INTO item_links (src_id, dst_id, kind) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                sorted(links),
            )
        cur.executemany(
            "INSERT INTO chunks (file_id, paper_id, section_key, text, page_from, page_to, item_ids, "
            "embedding) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::vector)",
            [
                (
                    file_id,
                    paper_id,
                    c.section_key,
                    pg_safe(c.text),
                    c.page_from,
                    c.page_to,
                    [ids[k] for k in c.item_keys if k in ids],
                    to_pgvector(c.embedding),
                )
                for c in analysis.chunks
            ],
        )
    save_citations(conn, file_id, analysis.citations, ids)
    return ids


def _id(cur) -> int:
    row = cur.fetchone()
    return row["id"] if isinstance(row, dict) else row[0]
