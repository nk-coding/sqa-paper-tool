"""Helpers shared by the project tool modules (registry, project gate, file lookup, base64)."""

from __future__ import annotations

import base64
import binascii

from ..common import AccessError, Viewer
from ..tools import Result, _project, _project_result, tool  # noqa: F401 - re-exported for the modules
from . import limits

__all__ = ["Result", "decode_b64", "project", "result", "text_offset", "tool", "uuid_arg"]


def project(conn, viewer: Viewer, min_role: str = "viewer", *, manuscript: bool = True):
    """``(project row, Who)`` of the token's project; membership and role re-checked on every call."""
    return _project(conn, viewer, min_role, manuscript=manuscript)


def result(who, data: dict, defer=None) -> Result:
    return _project_result(who, data, defer)


def decode_b64(content_base64: str, max_bytes: int = limits.MAX_UPLOAD_BYTES) -> bytes:
    text = str(content_base64 or "")
    if len(text) > (max_bytes * 4) // 3 + 8:
        raise AccessError(f"content is larger than {max_bytes // 2**20} MB; use the REST upload route",
                          "too_large", 413)
    try:
        data = base64.b64decode(text.split(",", 1)[-1] if text.startswith("data:") else text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AccessError("content_base64 is not valid base64", "invalid", 422) from exc
    if not data:
        raise AccessError("content is empty", "invalid", 422)
    return data


def text_offset(conn, who, path: str, quote: str) -> tuple[dict, int, int]:
    """``(file row, start, end)`` of the only occurrence of ``quote`` in a text file."""
    from ...writing import agent
    from ...writing import project as wp

    row = wp.text_file(conn, who.project_id, path=path)
    start = agent.find_unique(wp.read_text(conn, row["id"]), quote)
    return row, start, start + len(quote)


def uuid_arg(value, what: str) -> str:
    """An id argument; anything that is not a UUID is simply not found (never a database error)."""
    import uuid

    try:
        return str(uuid.UUID(str(value).strip()))
    except ValueError as exc:
        raise AccessError(f"{what} {value!r} not found", "not_found", 404) from exc
