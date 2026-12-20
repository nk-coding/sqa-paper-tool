"""Project file tree: list, create, upload (zip unpacks), rename/move, delete, raw content, zip download.

Text content goes through ``ydocs.service`` (live documents); generated files are read-only (409).
Every change publishes a ``files`` project event.
"""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from ... import db
from ...access.common import AccessError
from ...projects import events, materialize, store, uploads, zipio
from ...projects.access import ProjectViewer, project_viewer
from ...projects.errors import ProjectError
from ...writing import refs
from ...writing.project import BIB_GENERATED, Who
from ..errors import api_error
from .project_history import file_response

VIEWER = project_viewer("viewer")
EDITOR = project_viewer("editor")

router = APIRouter(prefix="/projects/{project_id}", tags=["project files"])

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
_CHUNK = 1024 * 1024


class FileBody(BaseModel):
    path: str = Field(min_length=1, max_length=512)
    kind: Literal["text", "folder"] = "text"
    content: str = Field(default="", max_length=8 * 1024 * 1024)


class FilePatch(BaseModel):
    path: str = Field(min_length=1, max_length=512)


def _fail(exc: ProjectError):
    return api_error(exc.status, exc.detail, exc.code)


def _changed(conn, project_id: str, action: str, paths: list[str]) -> None:
    events.publish(conn, project_id, "files", {"action": action, "paths": paths[:50]})


@router.get("/files")
def list_files(project_id: UUID, viewer: ProjectViewer = Depends(VIEWER)) -> list[dict]:
    with db.connection() as conn:
        return [store.file_to_api(r) for r in store.list_files(conn, str(project_id))]


@router.post("/files", status_code=201)
def create_file(project_id: UUID, body: FileBody,
                viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    pid = str(project_id)
    try:
        with db.connection() as conn:
            if body.kind == "folder":
                row = store.create_folder(conn, pid, body.path, viewer.actor())
            else:
                row = store.create_text_file(conn, pid, body.path, body.content, viewer.actor())
            _changed(conn, pid, "created", [row["path"]])
            return store.file_to_api(row)
    except ProjectError as exc:
        raise _fail(exc) from exc


async def _read_upload(file: UploadFile) -> bytes:
    chunks, total = [], 0
    while chunk := await file.read(_CHUNK):
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise api_error(413, f"upload is larger than {MAX_UPLOAD_BYTES // 2**20} MB")
        chunks.append(chunk)
    return b"".join(chunks)


def _store_upload(pid: str, path: str, filename: str, data: bytes, viewer: ProjectViewer) -> dict:
    with db.connection() as conn:
        if viewer.token_id:  # agents share one upload rate with upload_project_file (access.project_tools)
            from ...access.project_tools import limits

            limits.check_uploads(conn, str(viewer.user.id) if viewer.user else None)
        return uploads.save(conn, pid, path, filename, data, viewer.actor())


@router.post("/files/upload", status_code=201)
async def upload_file(project_id: UUID, file: Annotated[UploadFile, File()],
                      path: Annotated[str, Form(max_length=512)] = "",
                      viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    """Upload one file to ``path`` (default: its file name). A ``.zip`` unpacks below ``path``
    (a folder, '' = root) unless ``path`` itself ends in ``.zip``."""
    data = await _read_upload(file)
    filename = file.filename or ""
    target = path.strip() or ("" if uploads.is_zip(filename, data) else filename)
    if not target and not uploads.is_zip(filename, data):
        raise api_error(422, "path or file name required")
    try:
        return await run_in_threadpool(_store_upload, str(project_id), target, filename, data, viewer)
    except ProjectError as exc:
        raise _fail(exc) from exc
    except AccessError as exc:
        raise api_error(exc.status, exc.detail, exc.code) from exc


@router.patch("/files/{file_id}")
def rename_file(project_id: UUID, file_id: UUID, body: FilePatch,
                viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    pid = str(project_id)
    try:
        with db.connection() as conn:
            old = store.require_file(conn, pid, str(file_id))["path"]
            row = store.rename(conn, pid, str(file_id), body.path, viewer.actor())
            _changed(conn, pid, "renamed", [old, row["path"]])
            return store.file_to_api(row)
    except ProjectError as exc:
        raise _fail(exc) from exc


@router.delete("/files/{file_id}", status_code=204)
def delete_file(project_id: UUID, file_id: UUID,
                viewer: ProjectViewer = Depends(EDITOR)) -> None:
    pid = str(project_id)
    try:
        with db.connection() as conn:
            removed = store.delete_file(conn, pid, str(file_id), viewer.actor())
            _changed(conn, pid, "deleted", removed)
    except ProjectError as exc:
        raise _fail(exc) from exc


@router.get("/files/{file_id}/raw")
def raw_file(project_id: UUID, file_id: UUID,
             viewer: ProjectViewer = Depends(VIEWER)) -> Response:
    with db.connection() as conn:
        row = store.get_file(conn, str(project_id), str(file_id))
        if row is None or row["kind"] == "folder":
            raise api_error(404, "no such file")
        data = store.read_raw(conn, row)
        who = Who.of(viewer)
        if row["generated"] == BIB_GENERATED and who.is_external:
            data = refs.external_bib(conn, str(project_id), data.decode("utf-8"),
                                     guest=who.hides_confidential).encode("utf-8")
    return file_response(data, row["path"], row["mime"], text=row["kind"] == "text")


@router.get("/download.zip")
def download_zip(project_id: UUID, viewer: ProjectViewer = Depends(VIEWER)) -> Response:
    """The live sources; tokens and guests get sqa-refs.bib as it leaves the platform (``refs.left_out``)."""
    who = Who.of(viewer)
    with db.connection() as conn:
        project = store.require_project(conn, str(project_id))
        files = materialize.files(conn, str(project_id), external=who.is_external,
                                  guest=who.hides_confidential, lazy_binaries=True)
    return StreamingResponse(zipio.stream(files), media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{project["slug"]}.zip"'})
