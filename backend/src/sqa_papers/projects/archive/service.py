"""The archive jobs and their files (ADR 8 §3).

``project_export`` writes ``DATA_DIR/exports/<job>.sqaproj.zip`` for the owner who started it;
``project_import`` reads an upload from ``DATA_DIR/imports/`` and removes it afterwards; an upload that
is an ordinary LaTeX ZIP goes to :mod:`..latex_import`. Housekeeping
removes both kinds of file after ``ARCHIVE_KEEP_HOURS``. A refused archive ends its job ``done`` with
``refused`` problems (retrying cannot help); other failures are retried like any job."""

from __future__ import annotations

import logging
import re
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from ... import db, jobs
from ...config import settings
from .. import latex_import
from ..errors import ProjectError
from .export import export_project
from .importing import import_archive
from .reading import Refused

log = logging.getLogger(__name__)
EXPORT, IMPORT = "project_export", "project_import"
DEADLINE = 4 * 3600.0
SUFFIX = ".sqaproj.zip"
_UPLOAD = re.compile(r"^[0-9a-f]{32}\.zip$")


def exports_dir() -> Path:
    return settings.data_dir / "exports"


def imports_dir() -> Path:
    return settings.data_dir / "imports"


_EXPORT = re.compile(r"^[0-9a-z]{1,40}\.sqaproj\.zip$")


def export_file(name: str) -> Path:
    """The export a job's result names (only names ``run_export`` makes)."""
    if not _EXPORT.match(name or ""):
        raise ValueError("not an export name")
    return exports_dir() / name


def upload_path(name: str) -> Path:
    """The upload a job names; anything but the names ``new_upload`` makes is refused."""
    if not _UPLOAD.match(name or ""):
        raise ValueError("not an upload name")
    return imports_dir() / name


def new_upload() -> Path:
    imports_dir().mkdir(parents=True, exist_ok=True)
    return imports_dir() / f"{uuid.uuid4().hex}.zip"


def download_name(slug: str) -> str:
    return f"{slug}-{datetime.now(UTC).strftime('%Y-%m-%d')}{SUFFIX}"


def _progress(stage: str, done: int, total: int) -> None:
    jobs.progress({"stage": stage, "done": done, "total": total})


@jobs.handler(EXPORT, deadline=DEADLINE)
def run_export(payload: dict) -> dict:
    exports_dir().mkdir(parents=True, exist_ok=True)
    target = exports_dir() / f"{jobs.current() or uuid.uuid4().hex}{SUFFIX}"
    manifest = export_project(payload["project_id"], payload["user_id"], target, _progress)
    return {"file": target.name, "size": target.stat().st_size,
            "download": download_name(manifest["project"]["slug"]), "confidential": manifest["confidential"]}


def _import(path: Path, payload: dict) -> dict:
    """A project archive or, when the ZIP holds a ``.tex`` file (an archive never does), a LaTeX project."""
    if latex_import.is_latex_zip(path):
        try:
            return latex_import.import_zip(path, payload["user_id"], payload.get("name") or "")
        except ProjectError as exc:
            raise Refused(exc.detail) from exc
    return {"kind": "archive", **import_archive(path, payload["user_id"], admin=bool(payload.get("admin")),
                                                progress=_progress)}


@jobs.handler(IMPORT, deadline=DEADLINE)
def run_import(payload: dict) -> dict:
    path = upload_path(payload["upload"])
    try:
        report = _import(path, payload)
    except Refused as exc:
        path.unlink(missing_ok=True)
        return {"refused": exc.problems}
    except Exception:
        if jobs.last_attempt():
            path.unlink(missing_ok=True)
        raise
    path.unlink(missing_ok=True)
    return {"report": report}


def job_of(job_id: int, kind: str, user_id: str, project_id: str | None = None) -> dict | None:
    """The job if it is of ``kind`` and ``user_id`` started it (for ``project_id``); else None."""
    with db.connection() as conn:
        row = conn.execute("SELECT id, kind, payload, status, result, created_at, finished_at FROM jobs"
                           " WHERE id = %s", (job_id,)).fetchone()
    if row is None or row["kind"] != kind or str(row["payload"].get("user_id")) != str(user_id):
        return None
    if project_id is not None and str(row["payload"].get("project_id")) != str(project_id):
        return None
    return row


def status(row: dict) -> dict:
    """What the browser shows: ``queued`` | ``running`` (with progress) | ``done`` | ``failed``."""
    result = row["result"] or {}
    out = {"id": row["id"], "status": row["status"], "created_at": row["created_at"],
           "finished_at": row["finished_at"]}
    if row["status"] == "running":
        out["progress"] = result
    elif row["status"] == "done" and "refused" in result:
        out.update(status="failed", problems=result["refused"])
    elif row["status"] == "done":
        out.update({k: v for k, v in result.items() if k != "file"})
    elif row["status"] == "failed":
        out["problems"] = ["the job failed; see the server log"]
    return out


def collect_files() -> int:
    """Housekeeping: exports and uploads older than ``ARCHIVE_KEEP_HOURS``."""
    cutoff, removed = time.time() - settings.archive_keep_hours * 3600, 0
    for folder in (exports_dir(), imports_dir()):
        if not folder.exists():
            continue
        for path in folder.iterdir():
            try:
                if path.is_file() and path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except FileNotFoundError:
                continue
    if removed:
        log.info("removed %d old project archives", removed)
    return removed
