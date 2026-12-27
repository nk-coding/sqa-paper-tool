"""Whole papers for agent tokens (ADR 10): a paper the token's project
holds **non-confidentially** may be read whole — full text in reading order (paginated) and the PDF —
without caps or budget, still audited. A **confidential** project paper is refused here; it is
reachable only through the capped, budgeted excerpt tools and single figures/tables
(:func:`sqa_papers.access.visibility.whole_paper_allowed`)."""

from __future__ import annotations

import base64

from ... import blobs
from ..common import AccessError, Viewer, address, jsonable
from ..resolve import get_paper, require_ready
from ..visibility import whole_paper_allowed
from .common import Result, tool

MAX_ITEMS = 500
MAX_PDF_BYTES = 50 * 1024 * 1024


def _whole(conn, viewer: Viewer, paper: str) -> tuple[dict, str]:
    row = get_paper(conn, viewer, paper)
    file_id = require_ready(row)
    if not whole_paper_allowed(conn, viewer, str(row["id"])):
        raise AccessError("This paper is confidential in the project: only capped excerpts (search_paper, "
                          "get_passage, find_statement), single figures/tables and answers to questions "
                          "(ask_paper).", "confidential", 403)
    return row, file_id


@tool("get_paper_text", "read",
      "The whole text of a non-confidential project paper in reading order: every item (sections, "
      "sentences, figures, tables, equations, references) with key, page and address, `limit` items "
      "from `start` (next_start continues). Confidential papers: refused, use the capped tools.")
def get_paper_text(conn, viewer: Viewer, paper: str, start: int = 0, limit: int = 200) -> Result:
    row, file_id = _whole(conn, viewer, paper)
    first, count = max(0, int(start)), max(1, min(int(limit), MAX_ITEMS))
    rows = conn.execute(
        "SELECT kind, key, label, text, locator->'page' AS page, section_key FROM items WHERE file_id = %s "
        "ORDER BY ordinal, id OFFSET %s LIMIT %s", (file_id, first, count + 1)).fetchall()
    more = len(rows) > count
    items = [{**r, "address": address(row["ref"], r["key"])} for r in rows[:count]]
    total = conn.execute("SELECT count(*) AS n FROM items WHERE file_id = %s", (file_id,)).fetchone()["n"]
    data = {"paper": row["ref"], "paper_id": row["id"], "title": row.get("title"), "start": first,
            "items": items, "total": total, "next_start": first + count if more else None}
    chars = sum(len(i.get("text") or "") for i in items)
    return Result(jsonable(data), charges=[(str(row["id"]), chars)])


@tool("get_paper_pdf", "read",
      "The PDF of a non-confidential project paper, base64 (at most 50 MB; also GET "
      "/api/v1/agent/paper.pdf?paper=…). Confidential papers: refused.")
def get_paper_pdf(conn, viewer: Viewer, paper: str) -> Result:
    row, file_id = _whole(conn, viewer, paper)
    sha = conn.execute("SELECT sha256 FROM paper_files WHERE id = %s", (file_id,)).fetchone()["sha256"]
    if not blobs.exists(sha):
        raise AccessError("The PDF file is missing on the server.", "not_found", 404)
    path = blobs.path_for(sha)
    if path.stat().st_size > MAX_PDF_BYTES:
        raise AccessError("The PDF is larger than 50 MB.", "too_large", 413)
    data = {"paper": row["ref"], "paper_id": row["id"], "title": row.get("title"),
            "file_version": row.get("file_version"), "size": path.stat().st_size,
            "pdf_base64": base64.b64encode(path.read_bytes()).decode()}
    result = Result(jsonable(data))
    result.item_key = "pdf"
    return result
