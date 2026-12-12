"""Builds for agents (project tokens via MCP/REST and the built-in agent): compile (blocking or
started in the background), poll a build, its diagnostics, raw log and PDF, the compile targets, the
word count, and setting the main file.

The PDF and log are the project's own manuscript output, not library text, so they are not charged
against the paper budget; size caps keep single answers bounded (``MAX_PDF_BYTES``,
``MAX_LOG_CHARS`` per call with ``offset`` paging). Without a ``number``, "latest" means the newest
build of the target (``main_path``, default the project's main file).
"""

from __future__ import annotations

import base64

from .. import blobs, db
from ..access.common import AccessError, jsonable
from . import _ext
from .agent import MAX_DIAGNOSTICS
from .project import Who

MAX_LOG_CHARS = 100_000
MAX_PDF_BYTES = 25 * 1024 * 1024


def _refused(exc) -> AccessError:
    return AccessError(exc.detail, exc.code, exc.status)


def _capped(build: dict) -> dict:
    diags = list(build.get("diagnostics") or [])
    return jsonable({**build, "diagnostics": diags[:MAX_DIAGNOSTICS],
                     "diagnostics_truncated": len(diags) > MAX_DIAGNOSTICS})


def _viewer(who: Who):
    return _ext.project_viewer(who.project_id, who.role, who.user_id, who.token_id)


def compile_build(who: Who, main_path: str | None = None, wait: bool = True) -> dict:
    """Compile now (blocking, up to COMPILE_TIMEOUT) or, with ``wait=False``, start it and return the
    ``running`` build to poll with ``build_info``. Call without holding a connection."""
    service = _ext.builds()
    try:
        if wait:
            return _capped(service.compile(db.connection, who.project_id, _viewer(who), main_path))
        return _capped(service.start(db.connection, who.project_id, _viewer(who), main_path))
    except service.BuildError as exc:
        raise _refused(exc) from exc


def _row(conn, who: Who, number: int | None, main_path: str | None) -> dict:
    service = _ext.builds()
    if number is None:
        main_path = main_path or conn.execute("SELECT main_path FROM projects WHERE id = %s",
                                              (who.project_id,)).fetchone()["main_path"]
    row = service.get(conn, who.project_id, "latest" if number is None else int(number), main_path)
    if row is None:
        raise AccessError("No such build; compile the project first.", "not_found", 404)
    return row


def build_info(conn, who: Who, number: int | None = None, main_path: str | None = None) -> dict:
    """Status, counts, diagnostics (capped) and artifact URLs of a build."""
    return _capped(_ext.builds().to_api(_row(conn, who, number, main_path)))


def build_log(conn, who: Who, number: int | None = None, main_path: str | None = None,
              offset: int = 0) -> dict:
    """The raw log (LaTeX .log, .blg, latexmk output), ``MAX_LOG_CHARS`` per call from ``offset``."""
    row = _row(conn, who, number, main_path)
    text = blobs.path_for(row["log_sha256"]).read_text("utf-8", "replace") \
        if row["log_sha256"] and blobs.exists(row["log_sha256"]) else ""
    start = max(0, int(offset))
    chunk = text[start:start + MAX_LOG_CHARS]
    end = start + len(chunk)
    return {"number": row["number"], "main_path": row["main_path"], "offset": start, "text": chunk,
            "total_chars": len(text), "next_offset": end if end < len(text) else None}


def build_pdf(conn, who: Who, number: int | None = None, main_path: str | None = None) -> dict:
    """The PDF of a build, base64-encoded (at most ``MAX_PDF_BYTES``)."""
    row = _row(conn, who, number, main_path)
    if not row["pdf_sha256"] or not blobs.exists(row["pdf_sha256"]):
        raise AccessError(f"Build {row['number']} has no PDF ({row['status']}).", "no_pdf", 404)
    path = blobs.path_for(row["pdf_sha256"])
    size = path.stat().st_size
    if size > MAX_PDF_BYTES:
        raise AccessError(f"The PDF is larger than {MAX_PDF_BYTES // (1024 * 1024)} MB; download it via "
                          f"REST {_ext.builds().to_api(row)['pdf_url']}", "too_large", 413)
    return {"number": row["number"], "main_path": row["main_path"], "status": row["status"],
            "size": size, "pdf_base64": base64.b64encode(path.read_bytes()).decode()}


def targets(conn, who: Who) -> dict:
    return {"targets": _ext.builds().targets(conn, who.project_id)}


def word_count(who: Who, main_path: str | None = None) -> dict:
    """texcount of the main file (or target) and its includes. Call without holding a connection."""
    service = _ext.builds()
    try:
        return {"word_count": service.wordcount(db.connection, who.project_id, main_path)}
    except service.BuildError as exc:
        raise _refused(exc) from exc


def set_main_file(conn, who: Who, path: str) -> dict:
    """Make ``path`` (an existing .tex root document) the project's main file (editors)."""
    who.require("editor")
    service = _ext.builds()
    root = {t["path"] for t in service.targets(conn, who.project_id)}
    if path not in root:
        raise AccessError(f"{path} is not a root document of the project (an existing .tex file with "
                          "\\documentclass)", "not_a_root_document", 422)
    with _ext.project_errors():
        _ext.store().update_project(conn, who.project_id, {"main_path": path})
    from ..projects import events

    events.publish(conn, who.project_id, "project", {"fields": ["main_path"]})
    return {"main_path": path}
