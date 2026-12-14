"""``audit_log`` writer: one row per external-agent call (token, tool, paper or source, item, chars)."""

from __future__ import annotations

import json
import logging

from .common import Viewer

log = logging.getLogger(__name__)


def record(
    conn,
    viewer: Viewer,
    tool: str,
    *,
    paper_id: str | None = None,
    item_key: str | None = None,
    chars: int = 0,
    status: str = "ok",
    detail: dict | None = None,
    project_id: str | None = None,
    source_id: str | None = None,
) -> None:
    """Log a call of an external viewer; internal (session) calls are not audited here.

    ``project_id`` defaults to the viewer's project, so every paper access carries its project."""
    if not viewer.external:
        return
    project_id = project_id or getattr(viewer, "project_id", None)
    try:
        with conn.transaction():  # savepoint: a failed log row must not abort the caller's work
            conn.execute(
                "INSERT INTO audit_log (user_id, token_id, tool, paper_id, item_key, chars_returned, "
                "status, detail, project_id, source_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)",
                (viewer.user_id, viewer.token_id, tool, paper_id, item_key, int(chars), status,
                 json.dumps(detail or {}, default=str), project_id, source_id),
            )
    except Exception:  # noqa: BLE001 - never lose the answer because the log row failed
        log.exception("audit_log insert failed for tool %s", tool)
