"""Job handlers ``git_snapshot`` / ``git_apply_push`` and the idle sweeper.

The sweeper (a daemon thread started by ``worker_hook`` in the worker process) looks at
``projects.dirty_at`` every ``SWEEP_SECONDS`` and enqueues one ``git_snapshot`` per dirty
project with ``run_after = dirty_at + GIT_SNAPSHOT_IDLE`` (seconds, default 120).
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import timedelta

from .. import db, jobs
from . import git, lock
from . import repo as repo_mod
from .apply import apply_push
from .snapshot import snapshot

log = logging.getLogger(__name__)

SWEEP_SECONDS = 30.0
_sweeper: threading.Thread | None = None
_sweeper_lock = threading.Lock()


def idle_seconds() -> int:
    try:
        return int(os.environ.get("GIT_SNAPSHOT_IDLE", "120"))
    except ValueError:
        return 120


@jobs.handler("git_snapshot")
def snapshot_job(payload: dict) -> dict:
    """``{project_id, message?, allow_empty?}``; the last two come from a confidential-flag flip."""
    with db.connection() as conn:
        return {"sha": snapshot(conn, payload["project_id"], payload.get("message"),
                                allow_empty=bool(payload.get("allow_empty")))}


@jobs.handler("git_apply_push")
def apply_push_job(payload: dict) -> dict:
    """Apply a push that the HTTP request could not apply itself (retry path)."""
    pid, old, new = payload["project_id"], payload["old"], payload["new"]
    with lock.held(pid) as conn:
        row = conn.execute("SELECT git_head FROM projects WHERE id = %s", (pid,)).fetchone()
        if row is None:
            return {"skipped": "project gone"}
        head = row["git_head"]
        if head == new or head and _is_ancestor(pid, new, head):
            return {"skipped": "already applied"}
        return apply_push(conn, pid, head or old, new, payload.get("user_id"))


def _is_ancestor(project_id: str, ancestor: str, descendant: str) -> bool:
    return git.succeeds(repo_mod.path(project_id), "merge-base", "--is-ancestor", ancestor, descendant)


def snapshot_soon(conn, project_id: str) -> None:
    """Snapshot a project with unsnapshotted edits now instead of after the idle delay: a comment or claim
    was just made on its live text, and the history should show what it was written about
    (docs/develop/anchors.md). A queued snapshot is pulled forward; a running one is left alone (the
    sweeper queues the next one if edits remain)."""
    pid = str(project_id)
    row = conn.execute("SELECT dirty_at FROM projects WHERE id = %s", (pid,)).fetchone()
    if row is None or row["dirty_at"] is None:
        return
    mine = "kind = 'git_snapshot' AND payload->>'project_id' = %s"
    pending = conn.execute(f"UPDATE jobs SET run_after = least(run_after, now()) WHERE {mine} "
                           "AND status = 'queued' RETURNING id", (pid,)).fetchall()
    running = conn.execute(f"SELECT 1 FROM jobs WHERE {mine} AND status = 'running'", (pid,)).fetchone()
    if not pending and running is None:
        jobs.enqueue("git_snapshot", {"project_id": pid}, conn=conn)


def sweep(idle: int | None = None) -> int:
    """Enqueue snapshots for dirty projects without one queued; returns how many were added."""
    delay = timedelta(seconds=idle_seconds() if idle is None else idle)
    with db.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('sqa-git-sweep'))")
        rows = conn.execute(
            "SELECT p.id, p.dirty_at FROM projects p WHERE p.dirty_at IS NOT NULL AND p.deleted_at IS NULL"
            " AND NOT EXISTS ("
            " SELECT 1 FROM jobs j WHERE j.kind = 'git_snapshot' AND j.status IN ('queued', 'running')"
            " AND j.payload->>'project_id' = p.id::text)"
        ).fetchall()
        for r in rows:
            jobs.enqueue("git_snapshot", {"project_id": str(r["id"])}, run_after=r["dirty_at"] + delay,
                         conn=conn)
    return len(rows)


def _loop(stop: threading.Event) -> None:
    while not stop.wait(SWEEP_SECONDS):
        try:
            sweep()
        except Exception:  # noqa: BLE001 - a DB hiccup must not end the sweeper
            log.exception("git snapshot sweep failed")


def start_sweeper(stop: threading.Event | None = None) -> threading.Thread:
    """Start the sweeper thread once per process."""
    global _sweeper
    with _sweeper_lock:
        if _sweeper is None or not _sweeper.is_alive():
            _sweeper = threading.Thread(target=_loop, args=(stop or threading.Event(),),
                                        name="git-sweeper", daemon=True)
            _sweeper.start()
        return _sweeper
