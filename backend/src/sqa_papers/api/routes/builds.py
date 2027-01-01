"""Builds of a writing project: compile, build list/detail, artifacts (PDF with Range, SyncTeX, log),
word count, compile targets. Every route is gated by ``project_viewer`` (members, share links via
``X-Share-Token`` or ``?share=``, agent tokens); viewers may compile too — a build changes no
sources. Identical sources return the newest build, concurrent requests share the running one, and
below editor a project compiles at most every ``service.VIEWER_MIN_INTERVAL`` seconds (429 with
Retry-After)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from ... import blobs, db
from ...builds import auto, cite_labels, positions, preview, service
from ...projects.access import ProjectViewer, project_viewer
from ..errors import api_error

router = APIRouter(prefix="/projects", tags=["builds"])
Target = Annotated[str | None, Query(alias="main", max_length=1024)]

Viewer = Annotated[ProjectViewer, Depends(project_viewer("viewer"))]
# The preview prints suggestions nobody accepted yet, which tokens and share links never see of an agent
# (``writing.suggestions._withheld``): members only.
MemberOnly = Annotated[ProjectViewer, Depends(project_viewer("viewer", tokens_ok=False, guests_ok=False))]
_ARTIFACTS = {
    "output.pdf": ("pdf_sha256", "application/pdf"),
    "output.synctex.gz": ("synctex_sha256", "application/gzip"),
    "log": ("log_sha256", "text/plain; charset=utf-8"),
}


def _build_number(n: str) -> int | str:
    if n == "latest":
        return n
    if n.isdigit() and 0 < int(n) < 2**31:
        return int(n)
    raise api_error(404, "no such build")


def _row_or_404(project_id: UUID, n: str) -> dict:
    with db.connection() as conn:
        row = service.get(conn, str(project_id), _build_number(n))
    if not row:
        raise api_error(404, "no such build")
    return row


def _raise(exc: service.BuildError) -> NoReturn:
    err = api_error(exc.status, exc.detail, exc.code)
    if exc.retry_after:
        err.headers = {"Retry-After": str(exc.retry_after)}
    raise err from exc


class CompileBody(BaseModel):
    main_path: str | None = Field(default=None, max_length=1024)  # a root document; default: the main file


@router.post("/{project_id}/compile")
async def compile_project(project_id: UUID, viewer: Viewer, body: CompileBody | None = None) -> dict:
    """Compile the live sources now (synchronous, at most COMPILE_TIMEOUT) for the main file or the
    root document ``main_path`` and return the Build."""
    target = body.main_path if body else None
    try:
        return await run_in_threadpool(service.compile, db.connection, str(project_id), viewer, target)
    except service.BuildError as exc:
        _raise(exc)


@router.get("/{project_id}/builds")
def list_builds(project_id: UUID, viewer: Viewer, main: Target = None,
                limit: Annotated[int, Query(ge=1, le=200)] = 20) -> list[dict]:
    """Newest first, all targets or those of ``?main=``. Opening a project reads this list, so a
    stale target (sources changed since its newest build, or never built) gets an automatic build
    now (``builds.auto``) and stays active for automatic builds."""
    with db.connection() as conn:
        auto.request_if_stale(conn, str(project_id), main)
        return service.list_builds(conn, str(project_id), limit, main)


@router.get("/{project_id}/cite-labels")
def get_cite_labels(project_id: UUID, viewer: Viewer, main: Target = None) -> dict:
    """``{build, labels: {cite key: label}, papers: {paper id: [cite keys]}}``: how the newest PDF of the
    target (default: the main file) cites each paper, "[10]" or "Smith et al., 2020"."""
    with db.connection() as conn:
        return cite_labels.for_project(conn, str(project_id), main)


@router.get("/{project_id}/compile-targets")
def compile_targets(project_id: UUID, viewer: Viewer) -> list[dict]:
    """``[{path, main}]``: the main file and every other root document (``\\documentclass``)."""
    with db.connection() as conn:
        try:
            return service.targets(conn, str(project_id))
        except service.BuildError as exc:
            _raise(exc)


@router.get("/{project_id}/builds/{n}")
def get_build(project_id: UUID, n: str, viewer: Viewer) -> dict:
    """One build with diagnostics; ``n`` is the build number or ``latest``."""
    return service.to_api(_row_or_404(project_id, n))


def _blob_path(row: dict, artifact: str) -> tuple[Path, str]:
    column, media_type = _ARTIFACTS[artifact]
    sha = row[column]
    if not sha or not blobs.exists(sha):
        raise api_error(404, f"build {row['number']} has no {artifact}")
    return blobs.path_for(sha), sha


def _ranged(request: Request, path: Path, sha: str, media_type: str, cache: str) -> Response:
    """Single-range file response (pdf.js fetches PDFs in chunks)."""
    size = path.stat().st_size
    headers = {"Accept-Ranges": "bytes", "Cache-Control": cache, "ETag": f'"{sha}"'}
    if request.headers.get("if-none-match") == f'"{sha}"':
        return Response(status_code=304, headers=headers)
    try:
        rng = blobs.parse_range(request.headers.get("range"), size)
    except ValueError:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    start, end = rng or (0, size - 1)
    headers["Content-Length"] = str(end - start + 1)
    if rng:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return StreamingResponse(blobs.iter_range(path, start, end), status_code=206 if rng else 200,
                             media_type=media_type, headers=headers)


def _artifact(request: Request, project_id: UUID, n: str, artifact: str) -> Response:
    row = _row_or_404(project_id, n)
    path, sha = _blob_path(row, artifact)
    # A numbered build never changes; "latest" moves with every compile.
    cache = "private, no-cache" if n == "latest" else "private, max-age=86400, immutable"
    return _ranged(request, path, sha, _ARTIFACTS[artifact][1], cache)


@router.get("/{project_id}/builds/{n}/output.pdf")
def build_pdf(project_id: UUID, n: str, request: Request, viewer: Viewer) -> Response:
    return _artifact(request, project_id, n, "output.pdf")


@router.get("/{project_id}/builds/{n}/output.synctex.gz")
def build_synctex(project_id: UUID, n: str, request: Request, viewer: Viewer) -> Response:
    return _artifact(request, project_id, n, "output.synctex.gz")


@router.get("/{project_id}/builds/{n}/positions")
def build_positions(project_id: UUID, n: str, request: Request, viewer: Viewer) -> Response:
    """Exact PDF positions from the build's position build (``builds.positions``): ``{status: ready |
    pending | unavailable, reason?, items: {<anchor id>: {start, end}}, sentences: [{path, line, col,
    side, edge, pos}]}``, ``pos = {page, x, y, h}`` in PDF points from the page's top-left (``y`` the
    baseline). Same access as the build's PDF and SyncTeX. Revalidated on each use: a build's positions
    are refreshed for comments made after it."""
    row = _row_or_404(project_id, n)
    body = positions.to_api(row)
    headers = {"Cache-Control": "private, no-cache"}
    if body["status"] == "ready":
        headers["ETag"] = f'"{row["positions_sha256"]}"'
        if request.headers.get("if-none-match") == headers["ETag"]:
            return Response(status_code=304, headers=headers)
    return JSONResponse(body, headers=headers)


@router.get("/{project_id}/builds/{n}/log")
def build_log(project_id: UUID, n: str, request: Request, viewer: Viewer) -> Response:
    return _artifact(request, project_id, n, "log")


@router.get("/{project_id}/wordcount")
async def wordcount(project_id: UUID, viewer: Viewer, main: Target = None) -> dict:
    """texcount over the main file (or the root document ``?main=``) and its includes: words,
    headers, captions, math, per file."""
    try:
        return await run_in_threadpool(service.wordcount, db.connection, str(project_id), main)
    except service.BuildError as exc:
        _raise(exc)


def _preview_or_404(project_id: UUID, preview_id: UUID) -> dict:
    with db.connection() as conn:
        row = preview.get(conn, str(project_id), str(preview_id))
    if not row:
        raise api_error(404, "no such preview")
    return row


@router.post("/{project_id}/suggestion-preview")
async def make_suggestion_preview(project_id: UUID, viewer: MemberOnly,
                                  body: CompileBody | None = None) -> dict:
    """The PDF as if every pending suggestion had been accepted (``builds.preview``); the live text stays
    as it is. Identical text and suggestions answer from the last preview."""
    try:
        return await run_in_threadpool(preview.make, db.connection, str(project_id),
                                       body.main_path if body else None)
    except service.BuildError as exc:
        _raise(exc)


@router.get("/{project_id}/suggestion-preview/{preview_id}/positions")
def suggestion_preview_positions(project_id: UUID, preview_id: UUID, viewer: MemberOnly) -> dict:
    """Where the changes sit in the preview PDF, in the shape of a build's positions."""
    return preview.positions_of(db.connection, str(project_id), _preview_or_404(project_id, preview_id))


def _preview_artifact(request: Request, project_id: UUID, preview_id: UUID, artifact: str) -> Response:
    row = {**_preview_or_404(project_id, preview_id), "number": "preview"}
    path, sha = _blob_path(row, artifact)
    return _ranged(request, path, sha, _ARTIFACTS[artifact][1], "private, no-cache")


@router.get("/{project_id}/suggestion-preview/{preview_id}/output.pdf")
def suggestion_preview_pdf(project_id: UUID, preview_id: UUID, request: Request,
                           viewer: MemberOnly) -> Response:
    return _preview_artifact(request, project_id, preview_id, "output.pdf")


@router.get("/{project_id}/suggestion-preview/{preview_id}/output.synctex.gz")
def suggestion_preview_synctex(project_id: UUID, preview_id: UUID, request: Request,
                               viewer: MemberOnly) -> Response:
    return _preview_artifact(request, project_id, preview_id, "output.synctex.gz")
