"""The owner hears 7 days before a project archives itself (ADR 6 §7, ``project.auto_archive_soon``).

Run by the hourly housekeeping: every project that ``projects.auto_archive.due_soon`` lists within
``NOTICE_DAYS`` gets one notice to its owner (reason ``owner``: whatever their watch level), at most once
per quiet period: not again while an earlier notice is newer than the start of the current quiet period
(``due_at - days``). Activity restarts the period, so a project that goes quiet again is announced again.
"""

from __future__ import annotations

from .. import db
from ..projects import auto_archive
from . import record

NOTICE_DAYS = 7


def _noticed(conn, row: dict) -> bool:
    return conn.execute(
        "SELECT 1 FROM notification_events WHERE project_id = %s AND kind = 'project.auto_archive_soon' "
        "AND created_at >= %s - %s * interval '1 day'",
        (row["id"], row["due_at"], row["days"])).fetchone() is not None


def notify_due(conn) -> int:
    """Record the notices that are due; returns how many."""
    sent = 0
    for row in auto_archive.due_soon(conn, NOTICE_DAYS):
        if not row["owner_id"] or _noticed(conn, row):
            continue
        target = record.Target("project", str(row["id"]), detail={"due_at": row["due_at"].isoformat(),
                                                                   "days": row["days"]})
        if record.record(conn, None, "project.auto_archive_soon", str(row["id"]), target,
                         record.hint(watchers=False, owner=row["owner_id"])):
            sent += 1
    return sent


def run() -> int:
    with db.connection() as conn:
        return notify_due(conn)
