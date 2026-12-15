"""Track changes on top of suggestions (docs/develop/track-changes.md).

With "Track changes" on, typing in the editor never touches the live text: each contiguous edit is
a pending suggestion of its author (``tracked``), which the browser keeps revising while the author
types (``revise``) and withdraws once it changes nothing any more (``withdraw``). Editors accept or
reject one change at a time (``suggestions.accept``/``reject``) or all of a file, an author or the
project at once (``decide_all``). The live text, and with it git snapshots, history and the compiled
PDF, only ever holds accepted text.
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

from ..access.common import AccessError
from . import anchored, suggestions
from . import project as P
from .project import Who

DECISIONS = ("accept", "reject")
MAX_BULK = 2000


def _own_pending(conn, who: Who, suggestion_id: str) -> dict:
    """A pending suggestion the acting person made (tokens act as their owner)."""
    who.require("commenter")
    if not who.user_id:
        raise AccessError("Only signed-in members can revise their changes.", "forbidden", 403)
    row = suggestions._pending(conn, who.project_id, suggestion_id)
    if str(row["created_by"] or "") != who.user_id:
        raise AccessError("Only its author can revise or withdraw a suggestion.", "forbidden", 403)
    return row


def _drop(conn, who: Who, row: dict) -> None:
    conn.execute("DELETE FROM suggestions WHERE id = %s", (row["id"],))
    conn.execute("DELETE FROM anchors WHERE id = %s", (row["anchor_id"],))
    suggestions.changed(conn, who.project_id, row["id"], "withdrawn")


def withdraw(conn, who: Who, suggestion_id: str) -> None:
    """The author takes back their own pending suggestion (it is gone, not rejected)."""
    _drop(conn, who, _own_pending(conn, who, suggestion_id))


def revise(conn, who: Who, suggestion_id: str, *, replacement: str, file_id: str | None = None,
           start: int | None = None, end: int | None = None, rel_start: str | None = None,
           rel_end: str | None = None) -> dict:
    """The author's new version of their pending suggestion: a new replacement and, with ``file_id``,
    a new range (its text becomes the ``original`` accept expects). A revision that leaves the text as
    it is withdraws the suggestion: ``{"id", "status": "withdrawn"}``."""
    row = _own_pending(conn, who, suggestion_id)
    replacement = replacement or ""
    if len(replacement) > suggestions.MAX_REPLACEMENT:
        raise AccessError("replacement is too long", "too_large", 413)
    original = row["original"] or ""
    if file_id is not None:
        P.require_writable(P.text_file(conn, who.project_id, file_id))
        moved = anchored.reattach(conn, who.project_id, str(row["anchor_id"]), file_id, start, end,
                                  rel_start, rel_end, allow_empty=True)
        original = moved.get("quote") or ""
    if original == replacement:
        _drop(conn, who, row)
        return {"id": str(row["id"]), "status": "withdrawn"}
    # Evidence the agent named stays only for sentences the replacement still contains.
    evidence = [e for e in (row.get("evidence") or []) if str(e.get("sentence") or "") in replacement]
    conn.execute("UPDATE suggestions SET replacement = %s, original = %s, evidence = %s, updated_at = now() "
                 "WHERE id = %s", (replacement, original, Jsonb(evidence), row["id"]))
    suggestions.changed(conn, who.project_id, row["id"], "pending")
    return suggestions.get(conn, who.project_id, row["id"], external=who.is_external,
                           own=suggestions.own_of(who))


def _bulk_rows(conn, project_id: str, file_id: str | None, author: str | None) -> list[dict]:
    """Pending suggestions of the project, optionally of one file and one author (a user id, or
    ``agent`` for the project agent's), oldest first."""
    sql = ("SELECT s.id FROM suggestions s JOIN anchors a ON a.id = s.anchor_id "
           "WHERE s.project_id = %s AND s.status = 'pending'")
    params: list = [str(project_id)]
    if file_id:
        sql += " AND a.file_id = %s"
        params.append(str(file_id))
    if author == "agent":
        sql += " AND s.author_kind = 'agent'"
    elif author:
        if not P._is_uuid(author):
            raise AccessError("author must be a user id or 'agent'", "invalid", 422)
        sql += " AND s.author_kind = 'user' AND s.created_by = %s"
        params.append(author)
    return conn.execute(sql + f" ORDER BY s.created_at, s.id LIMIT {MAX_BULK}", params).fetchall()


def _decide_one(conn, who: Who, suggestion_id: str, decision: str) -> str:
    """``accepted`` | ``rejected`` | ``stale`` | ``failed`` (e.g. a read-only file); a failure rolls
    back only this suggestion."""
    try:
        with conn.transaction():
            if decision == "reject":
                suggestions.reject(conn, who, suggestion_id)
                return "rejected"
            return suggestions.accept(conn, who, suggestion_id)
    except AccessError:
        return "failed"


def decide_all(conn, who: Who, decision: str, *, file_id: str | None = None,
               author: str | None = None) -> dict:
    """Accept or reject every pending suggestion (of one file / one author). Each one is decided on
    its own: a stale one is marked stale and the rest go on. Counts per outcome plus the ids."""
    who.require("editor")
    if decision not in DECISIONS:
        raise AccessError("decision must be accept or reject", "invalid", 422)
    if file_id:
        P.text_file(conn, who.project_id, file_id)
    counts = {"accepted": 0, "rejected": 0, "stale": 0, "failed": 0}
    ids: dict[str, list[str]] = {k: [] for k in counts}
    for row in _bulk_rows(conn, who.project_id, file_id, author):
        outcome = _decide_one(conn, who, str(row["id"]), decision)
        counts[outcome] += 1
        ids[outcome].append(str(row["id"]))
    return {**counts, "ids": ids}
