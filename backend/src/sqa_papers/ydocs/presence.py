"""Project presence: who has which file of a project open, across all API processes.

One ``project_presence`` row per live document websocket (unlogged table, migration 008). The
``key`` is an opaque random id per connection, never a user id, so every viewer (members, share-link
guests, tokens) may see the same list. ``name`` comes from the server's view of the connection
(the user's display name, the guest's ``?guest=`` name), not from the browser's awareness state, so
nobody can appear under someone else's name; ``color`` is the cursor colour from the awareness
``user`` field (``#rgb``…``#rrggbbaa``, anything else is ignored).

- A row is written when the socket joins and deleted when it leaves; the colour follows awareness.
  Each change publishes a ``presence`` project event with the whole list:
  ``{users: [{key, name, color, file_id}], total}`` (at most ``MAX_LISTED`` users, sorted by name;
  ``file_id`` is null when the file was deleted while open).
- Publishing takes the project's ``presence:<project>`` transaction lock before it reads the list,
  so two changes from different processes cannot each publish a list without the other's change:
  the later commit always reads the earlier one, and the last event is the current list.
- The process holding the socket refreshes ``seen_at`` every ``HEARTBEAT_SECONDS`` (re-inserting
  rows that vanished, e.g. after a database crash truncated the unlogged table). Rows without a
  heartbeat for ``EXPIRE_SECONDS`` (a crashed API process) are deleted by any process with a live
  project-event hub, which then publishes the shorter list.
- SSE streams start with a ``presence`` frame (``snapshot``), so a new tab sees who is there.
"""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field

from .. import db

EXPIRE_SECONDS = 45
HEARTBEAT_SECONDS = 15.0
MAX_LISTED = 30
MAX_NAME = 80
EVENT = "presence"
_COLOR = re.compile(r"#[0-9a-fA-F]{3,8}")


@dataclass
class Presence:
    """The presence entry of one websocket."""

    project_id: str
    name: str
    file_id: str | None = None
    color: str | None = None
    key: str = field(default_factory=lambda: secrets.token_hex(8))


def color_of(state: object) -> str | None:
    """The cursor colour of an awareness state (``{"user": {"color": "#30bced"}}``), if valid."""
    user = state.get("user") if isinstance(state, dict) else None
    color = user.get("color") if isinstance(user, dict) else None
    return color if isinstance(color, str) and _COLOR.fullmatch(color) else None


_UPSERT = """
    INSERT INTO project_presence (key, project_id, file_id, name, color)
    SELECT u.key, u.project_id, (SELECT f.id FROM project_files f WHERE f.id = u.file_id), u.name, u.color
      FROM unnest(%s::text[], %s::uuid[], %s::uuid[], %s::text[], %s::text[])
           AS u(key, project_id, file_id, name, color)
     WHERE EXISTS (SELECT 1 FROM projects p WHERE p.id = u.project_id)
    ON CONFLICT (key) DO UPDATE SET seen_at = now()
    RETURNING project_id, (xmax = 0) AS inserted"""


def upsert(conn, entries: list[Presence]) -> None:
    """Insert or refresh ``entries``; publishes the list of every project that gained a row."""
    if not entries:
        return
    rows = conn.execute(_UPSERT, (
        [e.key for e in entries], [e.project_id for e in entries], [e.file_id for e in entries],
        [e.name[:MAX_NAME] for e in entries], [e.color for e in entries],
    )).fetchall()
    for project_id in sorted({str(r["project_id"]) for r in rows if r["inserted"]}):
        publish(conn, project_id)


def set_color(conn, entry: Presence) -> None:
    row = conn.execute(
        """UPDATE project_presence SET color = %s, seen_at = now()
           WHERE key = %s AND color IS DISTINCT FROM %s RETURNING project_id""",
        (entry.color, entry.key, entry.color),
    ).fetchone()
    if row:
        publish(conn, str(row["project_id"]))


def leave(conn, entry: Presence) -> None:
    row = conn.execute("DELETE FROM project_presence WHERE key = %s RETURNING project_id",
                       (entry.key,)).fetchone()
    if row:
        publish(conn, str(row["project_id"]))


def expire(conn) -> list[str]:
    """Delete rows without a heartbeat for ``EXPIRE_SECONDS``; returns the projects republished."""
    rows = conn.execute(
        """DELETE FROM project_presence WHERE seen_at < now() - make_interval(secs => %s)
           RETURNING project_id""", (EXPIRE_SECONDS,),
    ).fetchall()
    projects = sorted({str(r["project_id"]) for r in rows})
    for project_id in projects:
        publish(conn, project_id)
    return projects


def users(conn, project_id: str) -> dict:
    """``{users: [{key, name, color, file_id}], total}`` of the project's live connections."""
    rows = conn.execute(
        """SELECT key, name, color, file_id, count(*) OVER () AS total FROM project_presence
           WHERE project_id = %s AND seen_at > now() - make_interval(secs => %s)
           ORDER BY lower(name), key LIMIT %s""",
        (str(project_id), EXPIRE_SECONDS, MAX_LISTED),
    ).fetchall()
    listed = [{"key": r["key"], "name": r["name"], "color": r["color"],
               "file_id": str(r["file_id"]) if r["file_id"] else None} for r in rows]
    return {"users": listed, "total": rows[0]["total"] if rows else 0}


def publish(conn, project_id: str) -> None:
    """Publish the project's list; the lock (held to commit) orders concurrent publishers."""
    from ..projects import events

    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"presence:{project_id}",))
    events.publish(conn, project_id, EVENT, users(conn, project_id))


def snapshot(project_id: str) -> list[dict]:
    """The first frame of an SSE stream: the current presence list as an event."""
    with db.connection() as conn:
        return [{"project_id": str(project_id), "type": EVENT, "data": users(conn, project_id)}]


# -- synchronous wrappers for ``asyncio.to_thread`` ----------------------------------------------
def join_now(entry: Presence) -> None:
    with db.connection() as conn:
        upsert(conn, [entry])


def heartbeat_now(entries: list[Presence]) -> None:
    with db.connection() as conn:
        upsert(conn, entries)


def set_color_now(entry: Presence) -> None:
    with db.connection() as conn:
        set_color(conn, entry)


def leave_now(entry: Presence) -> None:
    with db.connection() as conn:
        leave(conn, entry)


def expire_now() -> list[str]:
    with db.connection() as conn:
        return expire(conn)
