"""Automatic archiving, per project, the owner opts in (docs/develop/data-model.md, "Automatic archiving").

``projects.auto_archive_days`` (NULL = off) is set by the owner in person (PATCH, refused to tokens). The
worker's hourly housekeeping (``run``) archives every project that has been quiet for that many days:

    due at = greatest(last activity, auto_archive_baseline) + auto_archive_days

**Activity** is what people (and their agents) do in the project, read from where it is recorded
(``LAST_ACTIVITY_SQL``): ``projects.updated_at`` (every text edit through ydocs, file-tree changes, settings
and papers added), comments (written, edited, threads resolved), suggestions (made, revised, decided),
claims (created, edited, reviewed, deleted: ``last_edited_at``/``reviewed_at``, not ``updated_at``, which the
background checker also bumps), validation-group sign-offs, project chats and new sources. Not activity:
builds, git snapshots, background checks and re-analysis, and reading.

**Baseline** (``auto_archive_baseline``): set when the setting changes and when someone restores the
project, so a restored project gets a full quiet period again instead of being archived at the next run.

``due_soon`` is the hook for warnings before archiving (the notifications feature, ADR 6): projects that
will be archived within a number of days.
"""

from __future__ import annotations

import logging

from .. import db
from . import events

log = logging.getLogger(__name__)

MIN_DAYS, MAX_DAYS, DEFAULT_DAYS = 14, 3650, 180
SOON_DAYS = 14  # the project list shows "archives in N days" from here on

LAST_ACTIVITY_SQL = """greatest(
    p.updated_at,
    (SELECT max(greatest(c.created_at, c.edited_at)) FROM comment_threads th
       JOIN comments c ON c.thread_id = th.id WHERE th.project_id = p.id),
    (SELECT max(th.resolved_at) FROM comment_threads th WHERE th.project_id = p.id),
    (SELECT max(greatest(s.created_at, s.updated_at, s.decided_at)) FROM suggestions s
      WHERE s.project_id = p.id),
    (SELECT max(greatest(cl.created_at, cl.last_edited_at, cl.reviewed_at, cl.deleted_at)) FROM claims cl
      WHERE cl.project_id = p.id),
    (SELECT max(gl.at) FROM validation_group_log gl JOIN validation_groups g ON g.id = gl.group_id
      WHERE g.project_id = p.id),
    (SELECT max(ch.updated_at) FROM chats ch WHERE ch.project_id = p.id),
    (SELECT max(so.created_at) FROM sources so WHERE so.project_id = p.id))"""

DUE_AT_SQL = (f"(greatest({LAST_ACTIVITY_SQL}, p.auto_archive_baseline)"
              " + p.auto_archive_days * interval '1 day')")

_ON = "p.auto_archive_days IS NOT NULL AND NOT p.archived"

# A column of project rows (alias ``p``): when the project will be archived; NULL when off or archived.
DUE_AT_COLUMN = f"CASE WHEN {_ON} THEN {DUE_AT_SQL} END AS auto_archive_at"


def due_soon(conn, within_days: int = SOON_DAYS) -> list[dict]:
    """Projects with automatic archiving on that will be archived within ``within_days`` (or are due now),
    earliest first: ``{id, title, owner_id, days, due_at}``. The hook for warnings before archiving."""
    return conn.execute(
        "SELECT * FROM (SELECT p.id, p.title, p.owner_id, p.auto_archive_days AS days,"
        f" {DUE_AT_SQL} AS due_at FROM projects p WHERE {_ON}) d"
        " WHERE d.due_at <= now() + %s * interval '1 day' ORDER BY d.due_at",
        (within_days,),
    ).fetchall()


def archive_due(conn) -> list[dict]:
    """Archive every project whose quiet period ran out, announce it to open clients, log it."""
    rows = conn.execute(
        f"UPDATE projects p SET archived = true, auto_archived_at = now()"
        f" WHERE {_ON} AND {DUE_AT_SQL} <= now() RETURNING p.id, p.title, p.auto_archive_days AS days",
    ).fetchall()
    for row in rows:
        events.publish(conn, str(row["id"]), "project", {"fields": ["archived"], "automatic": True})
        log.info("archived project %s (%s) automatically after %s days without activity",
                 row["id"], row["title"], row["days"])
    return rows


def run() -> int:
    """The housekeeping task: archive what is due; returns how many projects were archived."""
    with db.connection() as conn:
        return len(archive_due(conn))
