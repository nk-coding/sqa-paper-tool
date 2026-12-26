"""Project sources (ADR 2): the browser's routes. ``{source}`` is a source's key or id.

Reads: members, and share-link guests (a confidential source's content routes answer 403, ADR 10).
Writes (upload, cite a project file, add or refetch a web link, notes, remove): members with the
editor role. The
confidential flag: members with the editor role. Agent tokens use the tools (``list_sources``,
``read_source``, ``upload_source``, ``add_source``, ``refetch_source``, ``write_source_note``,
``publish_artefact``, ``remove_source``; docs/develop/agent-parity.md), which apply the caps and budget
for confidential sources, so these routes are closed to them.

The raw route answers inert: ``text/plain`` attachments with ``nosniff`` and a sandbox CSP, whatever
the bytes are (HTML artefacts included), so nothing a source holds ever runs as the app origin. An HTML
artefact reaches the browser only as JSON from ``/document`` (``srcdoc`` with the no-network policy in
front, for the sandboxed frame; ``sources.artefacts``). The image route serves an image source's pixels
for the viewer: the original bytes (PNG, JPEG or WebP, as Pillow identified them at upload) or a PNG
crop re-encoded from the decoded pixels, with the same ``nosniff`` and sandbox CSP.
"""

from __future__ import annotations

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from ... import db
from ...projects.access import ProjectViewer, project_viewer
from ...sources import artefacts, names, resolve, service, web
from ...writing.deps import access_errors
from ...writing.project import Who
from ..errors import api_error

router = APIRouter(prefix="/projects/{project_id}/sources", tags=["sources"])

READER = project_viewer("viewer", tokens_ok=False)
WRITER = project_viewer("editor", tokens_ok=False, guests_ok=False)
MAX_UPLOAD = 25 * 1024 * 1024
_CHUNK = 1024 * 1024
RAW_HEADERS = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox; default-src 'none'",
               "Cache-Control": "private, max-age=31536000, immutable"}


class AddSource(BaseModel):
    project_file: str = Field(min_length=1, max_length=1000)


class LinkBody(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


class NoteBody(BaseModel):
    text: str = Field(max_length=210_000)
    name: str | None = Field(default=None, max_length=200)


class SourcePatch(BaseModel):
    confidential: bool
    confirm: bool = False  # un-flagging needs it (``projects.confidentiality``)


class SourceSettings(BaseModel):
    row_key: list[Annotated[str, Field(max_length=200)]] | None = Field(default=None, max_length=8)


def _who(viewer: ProjectViewer) -> Who:
    return Who.of(viewer)


@router.get("")
def list_sources(viewer: ProjectViewer = Depends(READER)) -> list[dict]:
    with access_errors(), db.connection() as conn:
        return service.list_sources(conn, _who(viewer))


@router.post("", status_code=201)
def add_source(body: AddSource, viewer: ProjectViewer = Depends(WRITER)) -> dict:
    """Cite a project file as a source (created once, snapshotted now)."""
    with access_errors(), db.connection() as conn:
        return service.add_project_file(conn, _who(viewer), body.project_file)


async def _read_limited(file: UploadFile) -> bytes:
    """The upload's bytes, refused past 25 MB or the kind's own larger limit (data: 50 MB)."""
    limit = max(MAX_UPLOAD, resolve.for_kind(resolve.kind_for_name(names.split(file.filename)[0])).max_bytes)
    if file.size is not None and file.size > limit:
        raise api_error(413, "file too large")
    buf = bytearray()
    while chunk := await file.read(_CHUNK):
        buf += chunk
        if len(buf) > limit:
            raise api_error(413, "file too large")
    return bytes(buf)


@router.post("/upload", status_code=201)
async def upload_source(file: Annotated[UploadFile, File()], key: Annotated[str | None, Form()] = None,
                        detail: Annotated[str | None, Form(max_length=1000)] = None,
                        viewer: ProjectViewer = Depends(WRITER)) -> dict:
    """Upload a file (code; data by extension: .csv/.tsv, .json, .log/.txt/.out; images: PNG, JPEG,
    WebP): a new source, or a new version of the uploaded source ``key``. ``detail``: where the file is
    from, shown behind the name in brackets."""
    data = await _read_limited(file)
    with access_errors(), db.connection() as conn:
        return service.upload(conn, _who(viewer), file.filename or "", data, key=key or None,
                              detail=detail)


@router.post("/links", status_code=201)
def add_link(body: LinkBody, viewer: ProjectViewer = Depends(WRITER)) -> dict:
    """Add a web link: the source now, its fetch queued for the worker (``fetch.state``); only the URL
    leaves the house. A link the project has already answers that source (``existing``)."""
    with access_errors(), db.connection() as conn:
        return web.add_link(conn, _who(viewer), body.url)


@router.post("/{source}/refetch", status_code=202)
def refetch_link(source: str, viewer: ProjectViewer = Depends(WRITER)) -> dict:
    """Fetch a web link again (the worker; identical bytes make no version)."""
    with access_errors(), db.connection() as conn:
        return web.refetch(conn, _who(viewer), source)


@router.post("/notes", status_code=201)
def create_note(body: NoteBody, viewer: ProjectViewer = Depends(WRITER)) -> dict:
    with access_errors(), db.connection() as conn:
        return service.write_note(conn, _who(viewer), body.text, name=body.name)


@router.put("/{source}/note")
def save_note(source: str, body: NoteBody, viewer: ProjectViewer = Depends(WRITER)) -> dict:
    """A new version of a note (the editor saves debounced; identical text makes no version)."""
    with access_errors(), db.connection() as conn:
        return service.write_note(conn, _who(viewer), body.text, name=body.name, ident=source)


@router.get("/{source}")
def get_source(source: str, viewer: ProjectViewer = Depends(READER)) -> dict:
    with access_errors(), db.connection() as conn:
        return service.detail(conn, _who(viewer), source)


@router.get("/{source}/content")
def source_content(source: str, version: Annotated[str | None, Query(max_length=64)] = None,
                   selector: Annotated[str | None, Query(max_length=500)] = None,
                   offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
                   limit: Annotated[int | None, Query(ge=1, le=5000)] = None,
                   viewer: ProjectViewer = Depends(READER)) -> dict:
    """The text of a version (default: the head) or of the span ``selector`` names, with its locator
    and the address to cite; without a selector, kinds with a text layer (web) add it as ``layer``. Data
    sources answer a window (``offset``, ``limit``: rows, JSON children or lines) with its structure in
    ``data``."""
    with access_errors(), db.connection() as conn:
        out = service.read(conn, _who(viewer), source, version=version, selector=selector, offset=offset,
                           limit=limit, with_layer=not selector)
    return {k: v for k, v in out.items() if k != "pieces"}


@router.get("/{source}/document")
def source_document(source: str, version: Annotated[str | None, Query(max_length=64)] = None,
                    viewer: ProjectViewer = Depends(READER)) -> Response:
    """An HTML artefact for the sandboxed viewer: ``srcdoc`` (the page behind the no-network policy) and
    its citable elements with their static text. JSON only, never ``text/html``."""
    with access_errors(), db.connection() as conn:
        out = artefacts.document(conn, _who(viewer), source, version)
    return JSONResponse(out, headers={"X-Content-Type-Options": "nosniff",
                                      "Content-Security-Policy": "sandbox; default-src 'none'",
                                      "Cache-Control": "private, no-cache"})


@router.get("/{source}/versions/{version}/raw")
def source_raw(source: str, version: str, viewer: ProjectViewer = Depends(READER)) -> Response:
    """The bytes of a version as an inert attachment (never rendered or run by the browser)."""
    with access_errors(), db.connection() as conn:
        row, ver, data = service.raw(conn, _who(viewer), source, version)
    ext = ver.mime.split("/")[-1] if row["kind"] == "image" else "txt"  # still a text/plain attachment
    name = f"{row['key']}-{ver.short}.{ext}"
    headers = {**RAW_HEADERS, "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
               "ETag": f'"{ver.sha256}"'}
    return Response(data, media_type="text/plain; charset=utf-8", headers=headers)


@router.get("/{source}/image")
def source_image(source: str, version: Annotated[str | None, Query(max_length=64)] = None,
                 selector: Annotated[str | None, Query(max_length=500)] = None,
                 max_side: Annotated[int | None, Query(ge=16, le=8192)] = None,
                 viewer: ProjectViewer = Depends(READER)) -> Response:
    """An image source's pixels: the whole image of a version (default: the head) as uploaded, or the
    region ``selector`` names and/or scaled to ``max_side`` px as PNG."""
    with access_errors(), db.connection() as conn:
        if not selector and not max_side:
            row, ver, data = service.raw(conn, _who(viewer), source, version)
            if row["kind"] != "image":
                raise api_error(422, f"source {row['key']!r} is not an image")
            mime, tag = ver.mime, ver.sha256
        else:
            out = service.image(conn, _who(viewer), source, version=version, selector=selector,
                                max_side=max_side)
            ver, data, mime = out["version"], out["png"], "image/png"
            tag = f"{ver.sha256}-{out['span'].selector or 'whole'}-{max_side or 0}"
    cache = RAW_HEADERS["Cache-Control"] if version else "private, no-cache"
    headers = {**RAW_HEADERS, "Cache-Control": cache, "ETag": f'"{tag}"', "Content-Disposition": "inline"}
    return Response(data, media_type=mime, headers=headers)


@router.patch("/{source}")
def patch_source(source: str, body: SourcePatch, viewer: ProjectViewer = Depends(WRITER)) -> dict:
    """Mark a source confidential or open again (people only; project files stay open; un-flagging needs
    ``confirm``; a copy's locked source stays confidential)."""
    with access_errors(), db.connection() as conn:
        return service.set_confidential(conn, _who(viewer), source, body.confidential, confirm=body.confirm)


@router.put("/{source}/settings")
def source_settings(source: str, body: SourceSettings, viewer: ProjectViewer = Depends(WRITER)) -> dict:
    """A CSV/TSV source's ``row_key`` (the columns that identify its rows across versions)."""
    with access_errors(), db.connection() as conn:
        return service.set_row_key(conn, _who(viewer), source, body.row_key)


@router.delete("/{source}")
def remove_source(source: str, viewer: ProjectViewer = Depends(WRITER)) -> dict:
    with access_errors(), db.connection() as conn:
        return service.remove(conn, _who(viewer), source)
