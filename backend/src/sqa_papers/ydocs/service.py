"""Server-side reads and writes of live documents (agents, git, restore, generated files).

Writes are minimal: a target text becomes a diff-match-patch diff (semantic cleanup) applied
as Y.Text inserts/deletes in one transaction, so untouched text keeps its CRDT identity and
anchors, comments and claims on it survive. Server-side writers of one file are serialised
by a transaction-level advisory lock (two concurrent "replace with X" must not both insert X);
browser edits merge as CRDT updates as usual.

Offsets are Python string (code point) offsets.
"""

from __future__ import annotations

import psycopg
from diff_match_patch import diff_match_patch

from ..builds import auto
from . import store
from .model import Actor
from .text import apply_edits as _apply_to_text
from .text import capture, load_doc

__all__ = ["Actor", "apply_edits", "create_text", "diff_edits", "max_update_id", "read_text", "replace_text"]

Edit = tuple[int, int, str]


def _lock_writer(conn: psycopg.Connection, file_id: str) -> None:
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s::text, 8))", (str(file_id),))


def _load(conn: psycopg.Connection, file_id: str):
    updates, upto = store.load_updates(conn, file_id)
    doc, text = load_doc(None)
    for update in updates:
        doc.apply_update(update)
    return doc, text, upto


def read_text(conn: psycopg.Connection, file_id: str) -> str:
    return str(_load(conn, file_id)[1])


def diff_edits(old: str, new: str) -> list[Edit]:
    """Minimal ``(start, end, replacement)`` edits turning ``old`` into ``new`` (semantic cleanup)."""
    dmp = diff_match_patch()
    dmp.Diff_Timeout = 2.0
    diffs = dmp.diff_main(old, new)
    dmp.diff_cleanupSemantic(diffs)
    edits: list[Edit] = []
    pos = 0
    for op, chunk in diffs:
        if op == 0:
            pos += len(chunk)
            continue
        start, end, inserted = (pos, pos + len(chunk), "") if op < 0 else (pos, pos, chunk)
        if op < 0:
            pos += len(chunk)
        if edits and edits[-1][1] == start:  # a delete and an insert at the same place: one edit
            prev_start, _, prev_inserted = edits.pop()
            start, inserted = prev_start, prev_inserted + inserted
        edits.append((start, end, inserted))
    return edits


def _write(conn: psycopg.Connection, file_id: str, doc, text, edits: list[Edit], actor: Actor) -> int | None:
    update = capture(doc, lambda: _apply_to_text(text, edits)) if edits else None
    if update is None:
        return None
    deleted = sum(end - start for start, end, _ in edits)
    urgent = auto.is_big_edit(sum(len(inserted) for _, _, inserted in edits), deleted)
    return store.append(conn, file_id, update, actor, urgent)


def replace_text(conn: psycopg.Connection, file_id: str, new_text: str, actor: Actor) -> int | None:
    """Make the file's text ``new_text`` with a minimal update; its id, or None if unchanged."""
    _lock_writer(conn, file_id)
    doc, text, _ = _load(conn, file_id)
    return _write(conn, file_id, doc, text, diff_edits(str(text), new_text), actor)


def create_text(conn: psycopg.Connection, file_id: str, text: str, actor: Actor) -> None:
    """Initial content of a new text file (a no-op for empty text)."""
    replace_text(conn, file_id, text, actor)


def _check_edits(current: str, edits: list[Edit], expect: dict[int, str] | None) -> None:
    for start, old in (expect or {}).items():
        if current[start:start + len(old)] != old:
            raise ValueError(f"text at {start} changed (expected {old[:40]!r})")
    last_end = -1
    for start, end, _ in sorted(edits):
        if not 0 <= start <= end <= len(current):
            raise ValueError(f"edit ({start}, {end}) outside the text (length {len(current)})")
        if start < last_end:
            raise ValueError("edits overlap")
        last_end = end


def apply_edits(conn: psycopg.Connection, file_id: str, edits: list[Edit], actor: Actor,
                expect: dict[int, str] | None = None) -> int:
    """Apply ``(start, end, text)`` edits to the current text in one update.

    ``expect`` maps offsets to the substring that must be there (else ``ValueError``, nothing
    written). Returns the new update id (or the file's latest id when nothing changed).
    """
    _lock_writer(conn, file_id)
    doc, text, upto = _load(conn, file_id)
    _check_edits(str(text), edits, expect)
    written = _write(conn, file_id, doc, text, edits, actor)
    return written if written is not None else upto


def max_update_id(conn: psycopg.Connection, project_id: str) -> int:
    return store.max_update_id(conn, project_id)
