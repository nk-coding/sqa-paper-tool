"""Related work of a project (docs/REORG.md §4): its papers, adding them (identifier, title, PDF,
BibTeX, reuse), and the paper reader (structure, items, crops, PDF, search) under the project.

Reads: members, plus agent tokens and share-link guests (confidential papers included, ADR 10) for
the paper list/metadata. Changes: members with role ≥ editor
(tokens with projects:write, but never the confidential flag), never guests. The reader and the
related-work search are for members only — tokens read papers through the agent tools (whole for
non-confidential papers, capped excerpts for confidential ones; ``access.visibility``).
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from ... import bibtex, blobs, db, llm_usage, papers, project_papers
from ...access import items, references, search
from ...access.common import AccessError, jsonable
from ...projects.access import ProjectViewer, project_viewer
from ...writing import refs
from ..errors import api_error

router = APIRouter(prefix="/projects/{project_id}", tags=["related work"])

READER = project_viewer("viewer")
EDITOR = project_viewer("editor", guests_ok=False)
MEMBER = project_viewer("viewer", tokens_ok=False, guests_ok=False)

MAX_UPLOAD = 200 * 1024 * 1024
_CHUNK = 1024 * 1024


def _external(viewer: ProjectViewer) -> bool:
    """Share-link guests: the paper list without who added each paper (confidential papers are listed
    for them like the others, ADR 10)."""
    return viewer.is_guest


def _uid(viewer: ProjectViewer) -> str | None:
    return str(viewer.user.id) if viewer.user is not None else None


def _changed(conn, project_id: str) -> None:
    """The managed sqa-refs.bib lists every project paper: bring it up to date in the same transaction."""
    refs.regenerate(conn, project_id)


class AddBody(BaseModel):
    identifier: str = Field(default="", max_length=1000)
    title: str = Field(default="", max_length=1000)
    sha256: str = Field(default="", max_length=64)
    note: str = Field(default="", max_length=5000)


class LookupBody(BaseModel):
    identifier: str = Field(default="", max_length=1000)
    sha256: str = Field(default="", max_length=64)


class PaperPatch(BaseModel):
    confidential: bool | None = None
    confirm: bool = False  # un-flagging confidential needs it (``projects.confidentiality``)
    note: str | None = Field(default=None, max_length=5000)
    title: str | None = Field(default=None, max_length=1000)
    authors: list[dict[str, Any]] | None = None
    year: int | None = Field(default=None, ge=1000, le=2100)
    venue: str | None = Field(default=None, max_length=500)
    abstract: str | None = None


# ── the project's papers ──────────────────────────────────────────────────────────────


@router.get("/papers")
def list_papers(viewer: ProjectViewer = Depends(READER), state: str = "", q: str = "") -> list[dict]:
    with db.connection() as conn:
        return jsonable(project_papers.list_for(conn, viewer.project_id, external=_external(viewer),
                                                state=state, q=q))


@router.post("/papers", status_code=201)
def add_paper(body: AddBody, viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    """Add by DOI / arXiv id / title (the project's own row), or by ``sha256`` of a PDF this project
    uploaded before. Another project's paper is never linked (ADR 3 §2)."""
    source = "agent" if viewer.token_id else "search"
    try:
        with db.connection() as conn:
            if body.sha256:
                added = project_papers.add_by_sha(conn, viewer.project_id, body.sha256, user_id=_uid(viewer),
                                                  by_agent=bool(viewer.token_id))
                if added is None:
                    raise api_error(404, "no paper of this project has this PDF; upload it instead")
            elif body.identifier.strip() or body.title.strip():
                added = project_papers.add(conn, viewer.project_id, body.identifier.strip() or body.title,
                                           user_id=_uid(viewer), title=body.title, source=source,
                                           note=body.note, by_agent=bool(viewer.token_id))
            else:
                raise api_error(422, "send identifier, title or sha256")
            _changed(conn, viewer.project_id)
    except papers.PaperError as exc:
        raise api_error(422, str(exc), "bad_identifier") from exc
    return jsonable({**added.row, "reused": added.reused, "created": added.created,
                     "already": added.already})


@router.post("/papers/lookup")
def lookup(body: LookupBody, viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    """Does this project hold the paper already? Looks at the project's own papers only."""
    if not (body.identifier.strip() or body.sha256.strip()):
        raise api_error(422, "send identifier or sha256")
    with db.connection() as conn:
        return jsonable(project_papers.lookup(conn, viewer.project_id, identifier=body.identifier,
                                              sha256=body.sha256))


async def _read_limited(file: UploadFile) -> bytes:
    if file.size is not None and file.size > MAX_UPLOAD:
        raise api_error(413, "file too large")
    buf = bytearray()
    while chunk := await file.read(_CHUNK):
        buf += chunk
        if len(buf) > MAX_UPLOAD:
            raise api_error(413, "file too large")
    return bytes(buf)


def _upload(project_id: str, data: bytes, user_id: str | None, paper_id: str | None, by_agent: bool) -> dict:
    with db.connection() as conn:
        row = project_papers.upload(conn, project_id, data, user_id=user_id, paper_id=paper_id,
                                    by_agent=by_agent)
        _changed(conn, project_id)
    return jsonable(row)


@router.post("/papers/upload", status_code=201)
async def upload(file: Annotated[UploadFile, File()], paper_id: Annotated[UUID | None, Form()] = None,
                 viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    """Upload a PDF (dedup by sha256 → the existing analysis); ``paper_id`` = PDF of that project paper."""
    data = await _read_limited(file)
    try:
        return await run_in_threadpool(_upload, viewer.project_id, data, _uid(viewer),
                                       str(paper_id) if paper_id else None, bool(viewer.token_id))
    except papers.PaperError as exc:
        raise api_error(415 if "PDF" in str(exc) else 404, str(exc)) from exc


@router.get("/papers/{paper_id}")
def get_paper(paper_id: UUID, viewer: ProjectViewer = Depends(READER)) -> dict:
    with db.connection() as conn:
        row = project_papers.get_for(conn, viewer.project_id, str(paper_id), external=_external(viewer))
    if row is None:
        raise api_error(404, "no such paper in this project")
    return jsonable(row)


@router.patch("/papers/{paper_id}")
def patch_paper(paper_id: UUID, body: PaperPatch, viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    with db.connection() as conn:
        fields = body.model_dump(exclude_unset=True)
        confirm = fields.pop("confirm", False)
        if viewer.token_id and "confidential" in fields:  # docs/develop/agent-parity.md: people decide
            raise api_error(403, "agent tokens cannot change the confidential flag", "forbidden")
        if fields.get("confidential") is not None:
            try:
                project_papers.set_confidential(conn, viewer.project_id, str(paper_id), _uid(viewer),
                                                fields.pop("confidential"), confirm=confirm)
            except AccessError as exc:
                raise api_error(exc.status, exc.detail, exc.code) from exc
        row = project_papers.update(conn, viewer.project_id, str(paper_id), fields)
        if row is None:
            raise api_error(404, "no such paper in this project")
        _changed(conn, viewer.project_id)
    return jsonable(row)


@router.delete("/papers/{paper_id}", status_code=204)
def delete_paper(paper_id: UUID, viewer: ProjectViewer = Depends(EDITOR)) -> None:
    with db.connection() as conn:
        if not project_papers.remove(conn, viewer.project_id, str(paper_id)):
            raise api_error(404, "no such paper in this project")
        _changed(conn, viewer.project_id)


# ── BibTeX import ─────────────────────────────────────────────────────────────────────


async def _bibtex_body(request: Request) -> dict:
    """JSON ``{text, keys?, decisions?}`` or multipart (``file`` or ``text``)."""
    if (request.headers.get("content-type") or "").startswith("multipart/"):
        form = await request.form()
        upload_ = form.get("file")
        if upload_ is not None and hasattr(upload_, "read"):
            data = await upload_.read(bibtex.MAX_BIBTEX_BYTES + 1)
            if len(data) > bibtex.MAX_BIBTEX_BYTES:
                raise api_error(413, "BibTeX file too large")
            return {"text": data.decode("utf-8", errors="replace")}
        return {"text": str(form.get("text") or "")}
    try:
        body = await request.json()
    except ValueError as exc:
        raise api_error(422, "send JSON {text} or a multipart BibTeX file") from exc
    return body if isinstance(body, dict) else {}


def _text_of(body: dict) -> str:
    text = body.get("text")
    if not isinstance(text, str) or not text.strip():
        raise api_error(422, "send a BibTeX file or text")
    if len(text.encode("utf-8", "ignore")) > bibtex.MAX_BIBTEX_BYTES:
        raise api_error(413, "BibTeX file too large")
    return text


@router.post("/papers/bibtex/preview")
async def bibtex_preview(request: Request, viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    text = _text_of(await _bibtex_body(request))
    try:
        with db.connection() as conn:
            rows = bibtex.preview(conn, viewer.project_id, text)
    except bibtex.BibtexError as exc:
        raise api_error(422, str(exc)) from exc
    return {"rows": rows, "text": text}


def _import(project_id: str, body: dict, user_id: str | None, by_agent: bool) -> dict:
    """``keys`` = entries to import (others skipped); ``decisions`` = key → paper id | new | skip."""
    text = _text_of(body)
    decisions = {str(k): str(v) for k, v in (body.get("decisions") or {}).items()}
    keys = body.get("keys")
    try:
        with db.connection() as conn:
            if isinstance(keys, list):
                wanted = {str(k) for k in keys}
                for entry in bibtex.parse_entries(text):
                    decisions.setdefault(entry.key, "auto" if entry.key in wanted else "skip")
            counts = bibtex.commit(conn, project_id, text, user_id=user_id, decisions=decisions,
                                   by_agent=by_agent)
            _changed(conn, project_id)
            return counts
    except bibtex.BibtexError as exc:
        raise api_error(422, str(exc)) from exc


@router.post("/papers/bibtex/import")
async def bibtex_import(request: Request, viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    body = await _bibtex_body(request)
    return await run_in_threadpool(_import, viewer.project_id, body, _uid(viewer), bool(viewer.token_id))


# ── reader (members only) ─────────────────────────────────────────────────────────────


def _open(conn, viewer: ProjectViewer, paper_id: UUID) -> tuple[dict, str | None]:
    row = project_papers.get_for(conn, viewer.project_id, str(paper_id))
    if row is None:
        raise api_error(404, "no such paper in this project")
    return row, (str(row["current_file_id"]) if row.get("current_file_id") else None)


def _processing(conn, file_id: str | None, paper: dict) -> dict | None:
    """File status, its jobs and the ingest report (sources, warnings, embedding n of N)."""
    if not file_id:
        return None
    row = conn.execute("SELECT status, error, processed_at FROM paper_files WHERE id = %s",
                       (file_id,)).fetchone()
    steps = conn.execute(
        "SELECT kind, status, error, finished_at FROM jobs WHERE payload->>'file_id' = %s "
        "AND kind <> 'verify_claim' ORDER BY id", (file_id,),
    ).fetchall()
    return {**(row or {}), "steps": steps, "ingest": (paper.get("metadata") or {}).get("ingest")}


@router.get("/papers/{paper_id}/structure")
def structure(paper_id: UUID, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    with db.connection() as conn:
        paper, file_id = _open(conn, viewer, paper_id)
        body: dict = {"paper_id": paper["id"], "file_id": file_id, "ref": paper["ref"],
                      "state": paper["state"], "processing": _processing(conn, file_id, paper),
                      "missing_layers": paper["missing_layers"]}
        if file_id and paper["state"] == "ready":
            body["outline"] = items.outline(conn, file_id)
            body["counts"] = items.counts(conn, file_id)
            for kind in ("figure", "table", "equation", "reference"):
                body[kind + "s"] = items.list_items(conn, file_id, kind)
    return jsonable(body)


@router.get("/papers/{paper_id}/text")
def reading_text(paper_id: UUID, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    """The paper as reflowed text (the phone reader's Text view, ADR 7 §3); members only, like the reader."""
    with db.connection() as conn:
        paper, file_id = _open(conn, viewer, paper_id)
        if not file_id or paper["state"] != "ready":
            raise api_error(409, "paper has no analysed file", "not_ready")
        blocks = items.reading_text(conn, file_id)
    return jsonable({"paper_id": paper["id"], "file_id": file_id, "blocks": blocks})


@router.get("/papers/{paper_id}/citations")
def citations(paper_id: UUID, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    """The paper's citation markers with their boxes and its references, each with the project paper
    it is (ADR 12 §3–§5): what the reference card over a marker shows. Members only, like the reader."""
    with db.connection() as conn:
        paper, file_id = _open(conn, viewer, paper_id)
        if not file_id or paper["state"] != "ready":
            return {"paper_id": str(paper["id"]), "markers": [], "references": []}
        body = {"paper_id": paper["id"], "markers": references.markers_of(conn, file_id),
                "references": references.references_of(conn, viewer.project_id, file_id, str(paper["id"]))}
    return jsonable(body)


@router.get("/papers/{paper_id}/items/{key}")
def item(paper_id: UUID, key: str, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    with db.connection() as conn:
        paper, file_id = _open(conn, viewer, paper_id)
        if not file_id:
            raise api_error(409, "paper has no analysed file", "not_ready")
        try:
            row = items.get_item(conn, file_id, key)
        except AccessError as exc:
            raise api_error(exc.status, exc.detail, exc.code) from exc
    return jsonable({**row, "paper_id": paper["id"], "ref": paper["ref"]})


def _image(viewer: ProjectViewer, paper_id: UUID, key: str, max_px: int | None) -> bytes:
    with db.connection() as conn:
        _paper, file_id = _open(conn, viewer, paper_id)
        if not file_id:
            raise api_error(409, "paper has no analysed file", "not_ready")
        try:
            return items.crop_png(conn, file_id, items.get_item(conn, file_id, key), max_px=max_px)
        except AccessError as exc:
            raise api_error(exc.status, exc.detail, exc.code) from exc


@router.get("/papers/{paper_id}/items/{key}/image")
@router.get("/papers/{paper_id}/crop/{key}")
async def item_image(paper_id: UUID, key: str, max_px: int | None = Query(None, ge=64, le=4096),
                     viewer: ProjectViewer = Depends(MEMBER)) -> Response:
    png = await run_in_threadpool(_image, viewer, paper_id, key, max_px)
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/papers/{paper_id}/search")
def search_in_paper(paper_id: UUID, q: str = Query(min_length=1), k: int = Query(10, ge=1, le=50),
                    viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    with db.connection() as conn, llm_usage.attribute(viewer.project_id, _uid(viewer), "paper_search"):
        paper, file_id = _open(conn, viewer, paper_id)
        hits = search.search_file(conn, file_id, q, k=k) if file_id else []
    return jsonable({"paper_id": paper["id"], "query": q, "hits": hits})


@router.get("/papers/{paper_id}/pdf")
def get_pdf(paper_id: UUID, request: Request, viewer: ProjectViewer = Depends(MEMBER)) -> Response:
    """The current PDF, with single-range support for pdf.js."""
    with db.connection() as conn:
        _open(conn, viewer, paper_id)
        row = conn.execute(
            "SELECT f.sha256, f.size FROM papers p JOIN paper_files f ON f.id = p.current_file_id "
            "WHERE p.id = %s",
            (str(paper_id),)).fetchone()
    if not row:
        raise api_error(404, "this paper has no PDF yet")
    return _ranged_pdf(row["sha256"], request.headers.get("range"))


def _ranged_pdf(sha: str, range_header: str | None) -> Response:
    path = blobs.path_for(sha)
    size = path.stat().st_size
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=3600", "ETag": f'"{sha}"'}
    try:
        rng = blobs.parse_range(range_header, size)
    except ValueError:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    start, end = rng or (0, size - 1)
    headers["Content-Length"] = str(end - start + 1)
    if rng:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return StreamingResponse(blobs.iter_range(path, start, end), status_code=206 if rng else 200,
                             media_type="application/pdf", headers=headers)


# ── search over the related work ──────────────────────────────────────────────────────


@router.get("/related/search")
def related_search(q: str = Query(min_length=1, max_length=1000), k: int = Query(10, ge=1, le=50),
                   viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    """Best sentence per hit passage over the project's analysed papers (hybrid keyword search)."""
    with db.connection() as conn:
        ids = project_papers.ready_ids(conn, viewer.project_id)
        hits = search.search_papers(conn, ids, q, k=k)
        meta = {str(r["id"]): r for r in conn.execute(
            "SELECT id, ref, title, year FROM papers WHERE id = ANY(%s::uuid[])",
            ([str(h["paper_id"]) for h in hits],)).fetchall()}
    out = [{**h, "ref": meta[str(h["paper_id"])]["ref"], "title": meta[str(h["paper_id"])]["title"],
            "year": meta[str(h["paper_id"])]["year"], "page": (h.get("locator") or {}).get("page")}
           for h in hits]
    return jsonable({"query": q, "hits": out})
