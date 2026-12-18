"""A member's watch level in a project (ADR 6 §3): ``all | participating | mentions | off``.

It lives on the membership (``project_members.notify_level``, default ``participating``), so leaving a
project drops it. Only the member sets it, in person: no owner override, and agent tokens and share
links are refused at the route (a token has no inbox; the setting belongs to the person).
"""

from __future__ import annotations

from .record import LEVELS


def level_of(conn, project_id: str, user_id: str) -> str | None:
    row = conn.execute("SELECT notify_level FROM project_members WHERE project_id = %s AND user_id = %s",
                       (str(project_id), str(user_id))).fetchone()
    return row["notify_level"] if row else None


def set_level(conn, project_id: str, user_id: str, level: str) -> bool:
    """Set the member's own level; False when they are not a member."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {', '.join(LEVELS)}")
    return conn.execute("UPDATE project_members SET notify_level = %s WHERE project_id = %s AND user_id = %s",
                        (level, str(project_id), str(user_id))).rowcount == 1
