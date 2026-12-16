"""Anchors for comments, claims and suggestions through B's ``sqa_papers.anchors``."""

from __future__ import annotations

import base64
import binascii
from collections.abc import Callable
from typing import Any

from ..access.common import AccessError
from . import _ext
from . import project as P


def _b64(value: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AccessError("rel_start/rel_end must be base64", "invalid", 422) from exc


def _place(conn, project_id: str, file_id: str, start: int | None, end: int | None,
           rel_start: str | None, rel_end: str | None, allow_empty: bool,
           by_rel: Callable[[str, bytes, bytes], Any], by_offsets: Callable[[str, int, int], Any]) -> Any:
    """Validate a range of a project text file and hand it to ``by_rel`` (the browser's relative
    positions, preferred) or ``by_offsets`` (fallback while the client's update is not persisted)."""
    row = P.text_file(conn, project_id, file_id)
    if rel_start and rel_end:
        try:
            with conn.transaction():
                return by_rel(str(row["id"]), _b64(rel_start), _b64(rel_end))
        except ValueError as exc:  # the client's update is not persisted yet: use the offsets
            if start is None or end is None:
                raise AccessError("The server does not know these positions yet; retry in a moment.",
                                  "positions_unknown", 409) from exc
    if start is None or end is None:
        raise AccessError("start/end or rel_start/rel_end are required", "invalid", 422)
    length = len(P.read_text(conn, row["id"]))
    if not (0 <= start <= end <= length) or (start == end and not allow_empty):
        raise AccessError(f"range {start}..{end} is outside the text (0..{length}) or empty", "invalid", 422)
    try:
        return by_offsets(str(row["id"]), int(start), int(end))
    except ValueError as exc:
        raise AccessError(str(exc), "invalid", 422) from exc


def create(conn, project_id: str, file_id: str, start: int | None = None, end: int | None = None,
           rel_start: str | None = None, rel_end: str | None = None, *, allow_empty: bool = False) -> str:
    """Anchor id for a range of a project text file (offsets or the browser's relative positions)."""
    mod, pid = _ext.anchors(), str(project_id)
    return str(_place(conn, pid, file_id, start, end, rel_start, rel_end, allow_empty,
                      lambda fid, a, b: mod.create_from_client(conn, pid, fid, a, b),
                      lambda fid, s, e: mod.create(conn, pid, fid, s, e)))


def snapshot_origin(conn, project_id: str) -> None:
    """A comment thread or claim was just placed on live text: have git snapshot it now, so the history
    link of its origin (``writing.anchor_origin``) finds the text even if it changes within minutes."""
    from ..gitrepo import jobs as git_jobs

    git_jobs.snapshot_soon(conn, str(project_id))


def reattach(conn, project_id: str, anchor_id: str, file_id: str, start: int | None = None,
             end: int | None = None, rel_start: str | None = None, rel_end: str | None = None, *,
             allow_empty: bool = False) -> dict:
    """Move an existing anchor (same id) to a new range, confirmed by a person: state ``ok``,
    confidence 1. Returns B's resolved anchor."""
    mod, aid = _ext.anchors(), str(anchor_id)
    return _place(conn, str(project_id), file_id, start, end, rel_start, rel_end, allow_empty,
                  lambda fid, a, b: mod.reattach_from_client(conn, aid, fid, a, b),
                  lambda fid, s, e: mod.reattach(conn, aid, fid, s, e))


def resolve(conn, anchor_id: str) -> dict:
    """B's resolved anchor: ``{id, file_id, path, start, end, quote, state, confidence, rel_*}``."""
    return _ext.anchors().resolve(conn, str(anchor_id))


def as_json(conn, project_id: str, anchor_ids: list[str]) -> dict[str, dict]:
    """anchor id → API anchor JSON (one ``resolve_many`` pass over just these anchors)."""
    if not anchor_ids:
        return {}
    mod = _ext.anchors()
    wanted = list(dict.fromkeys(map(str, anchor_ids)))
    many = mod.resolve_many(conn, str(project_id), anchor_ids=wanted) or {}
    resolved = {str(k): v for k, v in many.items()}
    out = {}
    for aid in map(str, anchor_ids):
        hit = resolved.get(aid) or mod.resolve(conn, aid)
        out[aid] = mod.to_json(hit)
    return out
