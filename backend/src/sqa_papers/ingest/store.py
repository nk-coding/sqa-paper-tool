"""Write an `Analysis` for one file version, replacing whatever that file had before.

Runs on the caller's connection so the caller decides the transaction (handlers.py
wraps it together with the status updates).
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

from .embed import to_pgvector
from .model import Analysis

_ITEM_SQL = """
INSERT INTO items (file_id, paper_id, kind, key, parent_id, ordinal, label, text, locator, data, section_key)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
"""


def nul_free(value):
    """PostgreSQL text and jsonb cannot hold NUL characters; some PDFs' text layers contain them."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {k: nul_free(v) for k, v in value.items()}
    if isinstance(value, list):
        return [nul_free(v) for v in value]
    return value


def save_analysis(conn, paper_id, file_id, analysis: Analysis) -> dict[str, int]:
    """Insert items, links and chunks; returns key → item id."""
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
                    nul_free(item.label),
                    nul_free(item.text),
                    Jsonb(locator) if locator else None,
                    Jsonb(nul_free(item.data)) if item.data else None,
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
                    nul_free(c.text),
                    c.page_from,
                    c.page_to,
                    [ids[k] for k in c.item_keys if k in ids],
                    to_pgvector(c.embedding),
                )
                for c in analysis.chunks
            ],
        )
    return ids


def _id(cur) -> int:
    row = cur.fetchone()
    return row["id"] if isinstance(row, dict) else row[0]
