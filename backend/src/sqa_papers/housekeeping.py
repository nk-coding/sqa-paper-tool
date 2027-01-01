"""Periodic housekeeping, run by the worker (``run_due``) about once an hour:

- ``sessions.purge_expired``: expired sign-in sessions are deleted;
- ``collect_blobs``: blobs no row references any more are deleted from the blob store;
- ``collect_repositories``: git repositories of deleted projects are removed, the others get
  ``git gc --auto`` (``gc.auto`` is 0 in the repositories so requests never trigger it);
- ``projects.auto_archive.run``: projects whose owner switched on automatic archiving are archived once
  they were quiet for the chosen number of days (an event tells open clients, the log names them);
  ``notify.archive_notice.run`` tells their owners 7 days before;
- ``notify.inbox.purge``: notification retention (read ones after 90 days, all after 180; finished
  deliveries after 30 days);
- ``projects.archive.service.collect_files``: project archives (exports and uploads) after
  ``ARCHIVE_KEEP_HOURS``.

**Blob garbage collection is safe against concurrent writers by a grace period**: only a blob whose
file is older than ``BLOB_GC_GRACE_HOURS`` is a candidate, and ``blobs.put`` refreshes the file's
mtime when the bytes are stored again; a writer stores the blob first and commits the row that
names it within seconds, so a blob is never young-and-unreferenced for long enough to matter. The
references are read *after* the candidates are listed, and the mtime is checked again right
before the unlink. ``BLOB_REFERENCES`` must name every column that holds a blob hash: a guard test
checks every ``*sha256`` column of the migrations against it and ``NOT_BLOB_COLUMNS``. A missing
table makes the query fail, and then nothing is deleted.
"""

from __future__ import annotations

import logging
import shutil
import time
import uuid
from collections.abc import Callable
from pathlib import Path

from . import blobs, db
from .config import settings

log = logging.getLogger(__name__)

INTERVAL_SECONDS = 3600
BATCH = 1000
GIT_GC_AUTO = "6700"  # git's default threshold of loose objects

BLOB_REFERENCES: tuple[tuple[str, str], ...] = (
    ("paper_files", "sha256"),
    ("project_files", "sha256"),
    ("project_builds", "pdf_sha256"),
    ("project_builds", "synctex_sha256"),
    ("project_builds", "log_sha256"),
    ("project_builds", "positions_sha256"),
    ("suggestion_previews", "pdf_sha256"),
    ("suggestion_previews", "synctex_sha256"),
    ("source_versions", "sha256"),
)
# Hash columns that are not blob addresses (fingerprints of content, not stored bytes).
NOT_BLOB_COLUMNS: tuple[tuple[str, str], ...] = (
    ("project_builds", "source_sha256"),
    ("claim_source_evidence", "span_sha256"),
)

_last_run: float | None = None


def grace_seconds() -> int:
    return settings.blob_gc_grace_hours * 3600


def _referenced(conn, shas: list[str]) -> set[str]:
    union = " UNION ".join(f"SELECT {col} AS sha FROM {table} WHERE {col} = ANY(%(s)s)"
                           for table, col in BLOB_REFERENCES)
    return {r["sha"] for r in conn.execute(union, {"s": shas}).fetchall()}


def _old_files(pattern: str, cutoff: float) -> list[Path]:
    root = blobs.blob_dir()
    if not root.exists():
        return []
    out = []
    for path in root.glob(pattern):
        try:
            if path.stat().st_mtime < cutoff:
                out.append(path)
        except FileNotFoundError:
            continue
    return out


def _unlink_if_old(path: Path, cutoff: float) -> bool:
    try:
        if path.stat().st_mtime >= cutoff:  # stored again meanwhile
            return False
        path.unlink()
        return True
    except FileNotFoundError:
        return False


def collect_blobs() -> int:
    """Delete unreferenced blobs older than the grace period (and stale temp files); returns how many."""
    cutoff = time.time() - grace_seconds()
    candidates = _old_files("*/*.pdf", cutoff)
    removed = sum(_unlink_if_old(p, cutoff) for p in _old_files("*/*.tmp", cutoff))
    for start in range(0, len(candidates), BATCH):
        batch = candidates[start:start + BATCH]
        with db.connection() as conn:
            keep = _referenced(conn, [p.stem for p in batch])
        removed += sum(_unlink_if_old(p, cutoff) for p in batch if p.stem not in keep)
    if removed:
        log.info("blob garbage collection removed %s files", removed)
    return removed


def _repo_id(path: Path) -> str | None:
    try:
        return str(uuid.UUID(path.name.removesuffix(".git")))
    except ValueError:
        return None


def collect_repositories() -> int:
    """Remove repositories of deleted projects (older than the grace period); ``gc --auto`` the rest."""
    from .gitrepo import git, repo

    repos = {pid: p for p in repo.root().glob("*.git") if (pid := _repo_id(p))}
    if not repos:
        return 0
    with db.connection() as conn:
        live = {str(r["id"]) for r in conn.execute("SELECT id FROM projects WHERE id = ANY(%s::uuid[])",
                                                   (list(repos),)).fetchall()}
    cutoff, removed = time.time() - grace_seconds(), 0
    for pid, path in repos.items():
        if pid not in live and path.stat().st_mtime < cutoff:
            shutil.rmtree(path, ignore_errors=True)
            removed += 1
        elif pid in live:
            try:
                git.run(path, "-c", f"gc.auto={GIT_GC_AUTO}", "gc", "--auto", "--quiet")
            except git.GitError as exc:
                log.warning("git gc for project %s failed: %s", pid, exc)
    return removed


def _purge_sessions() -> None:
    from .auth import sessions

    sessions.purge_expired()


def _auto_archive() -> int:
    from .projects import auto_archive

    return auto_archive.run()


def _archive_notices() -> int:
    from .notify import archive_notice

    return archive_notice.run()


def _notification_retention() -> int:
    from .notify import delivery, inbox

    with db.connection() as conn:
        return inbox.purge(conn) + delivery.purge(conn)


def _project_archives() -> int:
    from .projects.archive import service

    return service.collect_files()


def _deleted_projects() -> int:
    from .projects import deletion

    return deletion.requeue()


TASKS: tuple[tuple[str, Callable[[], object]], ...] = (
    ("purge expired sessions", _purge_sessions),
    ("blob garbage collection", collect_blobs),
    ("git repositories", collect_repositories),
    ("automatic-archiving notices", _archive_notices),
    ("automatic archiving", _auto_archive),
    ("notification retention", _notification_retention),
    ("project archives", _project_archives),
    ("deleted projects", _deleted_projects),
)


def run_all() -> None:
    """Every task once; one failing task is logged and does not stop the others."""
    for name, task in TASKS:
        try:
            task()
        except Exception:  # noqa: BLE001 - housekeeping must never stop the worker
            log.exception("housekeeping: %s failed", name)


def run_due(now: float | None = None) -> bool:
    """Run the tasks if ``INTERVAL_SECONDS`` passed since the last run (the first call runs them)."""
    global _last_run
    now = time.monotonic() if now is None else now
    if _last_run is not None and now - _last_run < INTERVAL_SECONDS:
        return False
    _last_run = now
    run_all()
    return True
