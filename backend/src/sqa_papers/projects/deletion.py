"""Deleting a project: gone for everyone at once, its rows removed by the worker.

:func:`request` runs in the owner's request. It marks the project (``projects.deleted_at``) and takes
away every way in: memberships, invitations, share links and agent tokens. Everything that lists or opens
projects goes through one of these or through ``registry.project_exists``/``get_project``, which no longer
find it. The job then deletes the row; the cascade takes the rest, however long that needs. A job that
failed for good is queued again by the hourly housekeeping (:func:`requeue`)."""

from __future__ import annotations

import logging

from .. import db, jobs
from . import events

log = logging.getLogger(__name__)
KIND = "delete_project"
DEADLINE = 4 * 3600.0


def request(conn, project_id: str) -> None:
    """Hide the project and queue its removal, in the caller's transaction. Asking twice is harmless."""
    marked = conn.execute(
        "UPDATE projects SET deleted_at = now(), auto_archive_days = NULL, autobuild_since = NULL,"
        " dirty_at = NULL WHERE id = %s AND deleted_at IS NULL RETURNING id", (project_id,)).fetchone()
    if marked is None:
        return
    conn.execute("DELETE FROM project_members WHERE project_id = %s", (project_id,))
    conn.execute("DELETE FROM project_invitations WHERE project_id = %s", (project_id,))
    for table in ("project_share_links", "api_tokens"):  # revoked, not deleted: many rows may name them
        conn.execute(f"UPDATE {table} SET revoked_at = now() WHERE project_id = %s AND revoked_at IS NULL",
                     (project_id,))
    jobs.enqueue(KIND, {"project_id": str(project_id)}, conn=conn)
    events.publish_access(conn, str(project_id))  # open editors and event streams re-check and close


@jobs.handler(KIND, deadline=DEADLINE)
def remove(payload: dict) -> dict:
    """Delete the rows of a project that :func:`request` marked; no other project is ever touched."""
    with db.connection() as conn:
        gone = conn.execute("DELETE FROM projects WHERE id = %s AND deleted_at IS NOT NULL RETURNING id",
                            (payload["project_id"],)).fetchone()
    return {"deleted": gone is not None}


def requeue() -> int:
    """Queue the removal of every marked project that has no job waiting or running."""
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT p.id FROM projects p WHERE p.deleted_at IS NOT NULL AND NOT EXISTS (SELECT 1 FROM jobs j"
            " WHERE j.kind = %s AND j.status IN ('queued', 'running')"
            " AND j.payload->>'project_id' = p.id::text)", (KIND,)).fetchall()
        for row in rows:
            log.warning("project %s is marked deleted but still there; queueing its removal again", row["id"])
            jobs.enqueue(KIND, {"project_id": str(row["id"])}, conn=conn)
    return len(rows)
