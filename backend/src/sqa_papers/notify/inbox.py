"""The in-app inbox (ADR 6 §4): a person's notifications, newest first, below ``/api/me/notifications``.

Only notifications of projects the person is still a member of are listed (leaving a project hides
them). A row carries who did what where, the snippet (members can read that comment in the app anyway)
and the deep link target (``?thread=``, ``?suggestion=``, ``?claim=``, ``?group=`` on the project).
Retention (hourly housekeeping): read notifications older than 90 days and all older than 180 days go,
and events nobody holds any more with them.
"""

from __future__ import annotations

from ..access.common import jsonable

MAX_LIMIT = 100
READ_DAYS, ALL_DAYS = 90, 180

_ROWS = """SELECT n.id, n.reason, n.read_at, n.created_at, e.kind, e.actor_label, e.via, e.target_type,
    e.target_id, e.file_id, e.file_path, e.snippet, e.detail, p.id AS project_id, p.title AS project_title
  FROM notifications n
  JOIN notification_events e ON e.id = n.event_id
  JOIN projects p ON p.id = n.project_id
  JOIN project_members m ON m.project_id = n.project_id AND m.user_id = n.user_id
 WHERE n.user_id = %(u)s"""


def view(r: dict) -> dict:
    return jsonable({
        "id": r["id"], "kind": r["kind"], "reason": r["reason"], "read_at": r["read_at"],
        "created_at": r["created_at"], "project": {"id": r["project_id"], "title": r["project_title"]},
        "actor": {"label": r["actor_label"], "via": r["via"]},
        "target": {"type": r["target_type"], "id": r["target_id"]},
        "file_id": r["file_id"], "file_path": r["file_path"], "snippet": r["snippet"], "detail": r["detail"]})


def unread(conn, user_id: str) -> int:
    row = conn.execute(f"SELECT count(*) AS n FROM ({_ROWS} AND n.read_at IS NULL) x",
                       {"u": str(user_id)}).fetchone()
    return int(row["n"])


def list_for(conn, user_id: str, *, unread_only: bool = False, limit: int = 50,
             before: str | None = None) -> dict:
    """``{items, unread}``: the newest ``limit`` notifications (older than ``before``, an ISO time)."""
    sql = _ROWS + (" AND n.read_at IS NULL" if unread_only else "")
    params: dict = {"u": str(user_id), "limit": max(1, min(int(limit), MAX_LIMIT))}
    if before:
        sql += " AND n.created_at < %(before)s"
        params["before"] = before
    rows = conn.execute(sql + " ORDER BY n.created_at DESC, n.id LIMIT %(limit)s", params).fetchall()
    return {"items": [view(r) for r in rows], "unread": unread(conn, user_id)}


def mark_read(conn, user_id: str, ids: list[str] | None = None) -> int:
    """Mark the person's notifications read: ``ids``, or all of them."""
    sql = "UPDATE notifications SET read_at = now() WHERE user_id = %(u)s AND read_at IS NULL"
    params: dict = {"u": str(user_id)}
    if ids is not None:
        sql += " AND id = ANY(%(ids)s::uuid[])"
        params["ids"] = [str(i) for i in ids]
    return conn.execute(sql, params).rowcount


def purge(conn) -> int:
    """Retention: read ones after ``READ_DAYS``, all after ``ALL_DAYS``; events without notifications."""
    gone = conn.execute(
        "DELETE FROM notifications WHERE (read_at IS NOT NULL AND created_at < now() - %s * interval '1 day')"
        " OR created_at < now() - %s * interval '1 day'", (READ_DAYS, ALL_DAYS)).rowcount
    conn.execute("DELETE FROM notification_events e WHERE e.created_at < now() - interval '1 day' "
                 "AND NOT EXISTS (SELECT 1 FROM notifications n WHERE n.event_id = e.id)")
    return gone
