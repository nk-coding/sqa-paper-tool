"""``audit_log`` writer: one row per external-agent call (token, tool, paper or source, item, chars).

The excerpt budget, the upload allowance and the verify rate are counted from these rows, so the row
is part of the call (ADR 3 §8): it is written in the tool call's transaction, and if it cannot be
written the call fails and returns nothing (:class:`AuditFailed`). What goes into it is sanitised
first (:func:`clean_detail`, :func:`clean_text`): Postgres refuses NUL in text and jsonb and lone
surrogates in jsonb, so arguments must never be able to make the insert fail, and ``detail`` is capped
so one call cannot store megabytes."""

from __future__ import annotations

import json
import logging
import math
import re

from .common import AccessError, Viewer

log = logging.getLogger(__name__)

MAX_STRING = 300  # characters of one string in ``detail``
MAX_LIST = 20  # entries of one list (or keys of one object) in ``detail``
MAX_DEPTH = 4  # nesting below the top level of ``detail``
MAX_DETAIL_CHARS = 2000  # serialised ``detail``; beyond it only a cut preview is kept
_SURROGATE = re.compile("[\ud800-\udfff]")


class AuditFailed(AccessError):
    """The audit row of an external call could not be written; the call returns nothing."""

    def __init__(self) -> None:
        super().__init__("The call could not be logged, so it returned nothing; try again.",
                         "audit_failed", 500)


def clean_text(value: object, limit: int = MAX_STRING) -> str:
    """``value`` as text Postgres stores: no NUL, lone surrogates replaced, at most ``limit`` chars."""
    return _SURROGATE.sub("�", str(value).replace("\x00", ""))[:limit]


def _clean(value: object, depth: int) -> object:
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, str):
        return clean_text(value)
    if depth >= MAX_DEPTH:
        return "…"
    if isinstance(value, dict):
        out = {clean_text(k, 100): _clean(v, depth + 1) for k, v in list(value.items())[:MAX_LIST]}
        return out | ({"…": f"{len(value) - MAX_LIST} more"} if len(value) > MAX_LIST else {})
    if isinstance(value, (list, tuple, set, frozenset)):
        items = list(value)
        out = [_clean(v, depth + 1) for v in items[:MAX_LIST]]
        return out + ([f"… {len(items) - MAX_LIST} more"] if len(items) > MAX_LIST else [])
    return clean_text(value)


def clean_detail(detail: dict | None) -> dict:
    """``detail`` sanitised (NUL, lone surrogates, non-finite numbers) and capped (strings, lists,
    depth, total size); a detail still too large keeps its plain top-level values (``paper_ref``,
    ``error``, as far as they fit half the cap) and a preview of the rest, marked ``cut``."""
    clean = _clean(detail or {}, -1)
    text = json.dumps(clean, ensure_ascii=False, default=str)
    if len(text) <= MAX_DETAIL_CHARS:
        return clean
    plain = {k: v for k, v in clean.items() if not isinstance(v, (dict, list))}
    if len(json.dumps(plain, ensure_ascii=False)) > MAX_DETAIL_CHARS // 2:
        plain = {}
    room = MAX_DETAIL_CHARS
    while True:  # the preview is escaped again when serialised: shrink it until the whole fits
        out = plain | {"cut": True, "chars": len(text), "preview": text[:room]}
        size = len(json.dumps(out, ensure_ascii=False))
        if size <= MAX_DETAIL_CHARS or room <= 0:
            return out
        room -= size - MAX_DETAIL_CHARS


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
    """Log a call of an external viewer in ``conn``'s transaction; internal (session) calls are not
    audited here. Raises :class:`AuditFailed` (the transaction is then aborted, so the caller's work
    rolls back and nothing is returned) when the row cannot be written.

    ``project_id`` defaults to the viewer's project, so every paper access carries its project."""
    if not viewer.external:
        return
    project_id = project_id or getattr(viewer, "project_id", None)
    try:
        conn.execute(
            "INSERT INTO audit_log (user_id, token_id, tool, paper_id, item_key, chars_returned, "
            "status, detail, project_id, source_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s)",
            (viewer.user_id, viewer.token_id, clean_text(tool, 200), paper_id,
             None if item_key is None else clean_text(item_key), int(chars), clean_text(status, 100),
             json.dumps(clean_detail(detail), default=str), project_id, source_id),
        )
    except Exception as exc:
        log.exception("audit_log insert failed for tool %s; the call fails", clean_text(tool, 200))
        raise AuditFailed() from exc
