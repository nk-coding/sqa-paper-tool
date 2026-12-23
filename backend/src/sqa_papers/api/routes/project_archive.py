"""Project export and import (ADR 8 §3; docs/develop/project-archive.md).

Owners export: ``POST /projects/{id}/export`` starts a job, ``GET …/exports/{job}`` tells its progress
and ``GET …/exports/{job}/file`` hands the archive to the owner who started it. Any signed-in user
imports: ``POST /projects/import`` takes the archive, or an ordinary LaTeX ZIP (Overleaf's download),
as the request body (at most ``IMPORT_MAX_MB``) and its file name as ``name``,
``GET /projects/imports/{job}`` tells progress, problems and, when done, the new project and the report.
Agent tokens and share links reach none of them (docs/develop/agent-parity.md)."""

from __future__ import annotations

from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse

from ... import db, jobs
from ...config import settings
from ...projects.access import ProjectViewer, project_viewer
from ...projects.archive import service
from ..deps import User, current_user
from ..errors import api_error

router = APIRouter(prefix="/projects", tags=["projects"])
OWNER_ONLY = project_viewer("owner", tokens_ok=False, guests_ok=False)
MB = 1024 * 1024


@router.post("/{project_id}/export", status_code=202)
def start_export(project_id: UUID, viewer: ProjectViewer = Depends(OWNER_ONLY)) -> dict:
    """Queue the export of the whole project, confidential papers and sources included (owners only)."""
    with db.connection() as conn:
        job_id = jobs.enqueue(service.EXPORT, {"project_id": str(project_id), "user_id": viewer.user_id},
                              conn=conn)
    return {"id": job_id, "status": "queued"}


def _export_job(project_id: UUID, job_id: int, viewer: ProjectViewer) -> dict:
    row = service.job_of(job_id, service.EXPORT, viewer.user_id or "", str(project_id))
    if row is None:
        raise api_error(404, "no such export", "not_found")
    return row


@router.get("/{project_id}/exports/{job_id}")
def export_status(project_id: UUID, job_id: int, viewer: ProjectViewer = Depends(OWNER_ONLY)) -> dict:
    return service.status(_export_job(project_id, job_id, viewer))


@router.get("/{project_id}/exports/{job_id}/file")
def export_file(project_id: UUID, job_id: int, viewer: ProjectViewer = Depends(OWNER_ONLY)) -> FileResponse:
    """The archive, to the owner who started the export, while it is kept (``ARCHIVE_KEEP_HOURS``)."""
    row = _export_job(project_id, job_id, viewer)
    result = row["result"] or {}
    if row["status"] != "done" or "file" not in result:
        raise api_error(409, "the export is not ready", "not_ready")
    try:
        path = service.export_file(result["file"])
    except ValueError:
        raise api_error(404, "no such export", "not_found") from None
    if not path.is_file():
        raise api_error(410, "the export was removed; start a new one", "gone")
    name = quote(result.get("download") or path.name)
    return FileResponse(path, media_type="application/zip", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{name}", "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff"})


async def _receive(request: Request) -> str:
    """The request body into ``DATA_DIR/imports``; 413 beyond ``IMPORT_MAX_MB``."""
    cap = settings.import_max_mb * MB
    too_large = api_error(413, f"the archive is larger than {settings.import_max_mb} MB", "too_large")
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > cap:
        raise too_large
    target, size = service.new_upload(), 0
    try:
        with target.open("wb") as fh:
            async for chunk in request.stream():
                size += len(chunk)
                if size > cap:
                    raise too_large
                fh.write(chunk)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    if size == 0:
        target.unlink(missing_ok=True)
        raise api_error(422, "send the archive as the request body", "invalid")
    return target.name


@router.post("/import", status_code=202)
async def start_import(request: Request, name: str = Query("", max_length=300),
                       user: User = Depends(current_user)) -> dict:
    """Queue the import of an archive or a LaTeX ZIP as a new project owned by the caller (ADR 8 decision
    5); a LaTeX project is titled after the file ``name``."""
    payload = {"upload": await _receive(request), "user_id": str(user.id), "admin": bool(user.is_admin),
               "name": name}
    return {"id": jobs.enqueue(service.IMPORT, payload), "status": "queued"}


@router.get("/imports/{job_id}")
def import_status(job_id: int, user: User = Depends(current_user)) -> dict:
    row = service.job_of(job_id, service.IMPORT, str(user.id))
    if row is None:
        raise api_error(404, "no such import", "not_found")
    return service.status(row)
