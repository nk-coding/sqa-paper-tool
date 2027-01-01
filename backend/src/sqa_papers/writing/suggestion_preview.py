"""The sources as they would read after "Accept all", without touching the live text.

``applied`` follows ``tracked.decide_all``: pending suggestions are taken oldest first, each needs its
anchor in place with the text it was made against, and one whose passage an older one already changed
is left out (accepting it would turn it ``stale``). All offsets are code points of the live text
(``start``/``end``) or of the preview text (``new_start``/``new_end``).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .. import anchors as anchor_store

MAX_CHANGES = 2000  # tracked.MAX_BULK: what "Accept all" decides at once


@dataclass
class Applied:
    changes: list[dict] = field(default_factory=list)     # applied, in text order per file
    skipped: list[dict] = field(default_factory=list)     # {id, path, reason}
    texts: dict[str, str] = field(default_factory=dict)   # file id → preview text, changed files only
    paths: dict[str, str] = field(default_factory=dict)   # file id → path, changed files only
    anchors: dict[str, dict] = field(default_factory=dict)  # every placed anchor in preview offsets


def _skip_reason(row: dict, anchor: dict | None, file: dict | None) -> str | None:
    """Why accepting the suggestion alone would fail, or None."""
    original = row["original"] or ""
    if not anchor or anchor.get("state") == "orphaned" or file is None or anchor.get("start") is None:
        return "stale"
    if file["generated"]:
        return "read_only"
    if file["text"][anchor["start"]:anchor["end"]] != original:
        return "stale"
    return None


def _collides(a: dict, b: dict) -> bool:
    """Two changes of one file whose passages share text, or an insertion inside the other's passage."""
    return a["start"] < b["end"] and b["start"] < a["end"]


def shift(changes: list[dict], offset: int, *, end: bool = False) -> int:
    """A live offset in the preview text (``changes`` in text order). Inside a replaced passage it is the
    replacement's start, or its end for the ``end`` of a range."""
    delta = 0
    for c in changes:
        if c["end"] < offset or (c["end"] == offset and (c["start"] < c["end"] or not end)):
            delta = c["new_end"] - c["end"]
        elif c["start"] < offset:
            return c["new_end"] if end else c["new_start"]
        else:
            break
    return offset + delta


def _files(conn, project_id: str, ids: set[str]) -> dict[str, dict]:
    from ..ydocs import service as ydocs

    rows = conn.execute("SELECT id, path, generated FROM project_files WHERE project_id = %s"
                        " AND kind = 'text' AND id = ANY(%s::uuid[])", (project_id, list(ids))).fetchall()
    return {str(r["id"]): {**r, "text": ydocs.read_text(conn, str(r["id"]))} for r in rows}


def _rewrite(text: str, changes: list[dict]) -> str:
    """Apply ``changes`` (text order) and set their ``new_start``/``new_end``."""
    parts, last, size = [], 0, 0
    for c in changes:
        parts.append(text[last:c["start"]])
        size += c["start"] - last
        c["new_start"], c["new_end"] = size, size + len(c["replacement"])
        parts.append(c["replacement"])
        size, last = c["new_end"], c["end"]
    return "".join([*parts, text[last:]])


def applied(conn, project_id: str) -> Applied:
    """Every pending suggestion applied to a copy of the live text."""
    rows = conn.execute(
        "SELECT id, anchor_id, original, replacement FROM suggestions WHERE project_id = %s"
        " AND status = 'pending' ORDER BY created_at, id LIMIT %s", (project_id, MAX_CHANGES)).fetchall()
    out = Applied()
    resolved = anchor_store.resolve_many(conn, project_id)
    files = _files(conn, project_id, {a["file_id"] for a in resolved.values() if a.get("file_id")})
    taken: dict[str, list[dict]] = {}
    for row in rows:
        anchor = resolved.get(str(row["anchor_id"]))
        file = files.get(str(anchor["file_id"])) if anchor and anchor.get("file_id") else None
        reason = _skip_reason(row, anchor, file)
        if reason is None:
            change = {"id": str(row["id"]), "anchor_id": str(row["anchor_id"]), "file_id": str(file["id"]),
                      "path": file["path"], "start": anchor["start"], "end": anchor["end"],
                      "replacement": row["replacement"] or ""}
            others = taken.setdefault(change["file_id"], [])
            if not any(_collides(change, o) for o in others):
                others.append(change)
                continue
            reason = "overlap"
        out.skipped.append({"id": str(row["id"]), "path": file["path"] if file else None, "reason": reason})
    for file_id, changes in taken.items():
        # Stable: of several at one place the older stands first; an insertion before a replacement there.
        changes.sort(key=lambda c: (c["start"], c["end"]))
        out.texts[file_id] = _rewrite(files[file_id]["text"], changes)
        out.paths[file_id] = files[file_id]["path"]
        out.changes += changes
    _place_anchors(out, resolved, taken, files)
    return out


def _place_anchors(out: Applied, resolved: dict[str, dict], taken: dict[str, list[dict]],
                   files: dict[str, dict]) -> None:
    own = {c["anchor_id"]: c for c in out.changes}
    for anchor_id, a in resolved.items():
        file_id = str(a["file_id"]) if a.get("file_id") else ""
        if a.get("state") == "orphaned" or a.get("start") is None or file_id not in files:
            continue
        change, changes = own.get(str(anchor_id)), taken.get(file_id, [])
        start, end = (change["new_start"], change["new_end"]) if change else (
            shift(changes, a["start"]), shift(changes, a["end"], end=True))
        out.anchors[str(anchor_id)] = {"file_id": file_id, "path": files[file_id]["path"],
                                       "start": start, "end": max(start, end)}
