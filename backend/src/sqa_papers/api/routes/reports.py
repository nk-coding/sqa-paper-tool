"""Reports of a project (``/projects/{id}/reports``): agent-written (or edited) Markdown with live
citations; private to their owner, shareable with members (``shared_with``) or all members
(``shared_all``); exports (md, bib with the project's managed keys, LaTeX zip). Members only."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ... import config
from ...chat import export, store
from ...projects.access import ProjectViewer, project_viewer
from ..errors import api_error

MEMBER = project_viewer("viewer", tokens_ok=False, guests_ok=False)
router = APIRouter(prefix="/projects/{project_id}/reports", tags=["reports"])


class ReportCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    markdown: str = Field(default="", max_length=500_000)
    chat_id: UUID | None = None
    sources: list[dict] = Field(default_factory=list)


class ReportPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    markdown: str | None = Field(default=None, max_length=500_000)


class ShareBody(BaseModel):
    user_ids: list[UUID] = Field(default_factory=list, max_length=500)
    all: bool = False


def _report(report_id: UUID, viewer: ProjectViewer, write: bool = False) -> dict:
    rep = store.get_report(str(report_id))
    if not rep or str(rep["project_id"]) != viewer.project_id:
        raise api_error(404, "report not found")
    uid = viewer.user.id
    own = str(rep["owner_id"]) == uid
    readable = own or rep.get("shared_all") or uid in {str(u) for u in rep.get("shared_with") or []}
    if not readable or (write and not own):
        raise api_error(404, "report not found")
    return rep


@router.get("")
def list_reports(viewer: ProjectViewer = Depends(MEMBER)) -> list[dict]:
    return store.list_reports(viewer.user.id, viewer.project_id)


@router.post("", status_code=201)
def create_report(body: ReportCreate, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    sources = body.sources
    chat_id = str(body.chat_id) if body.chat_id else None
    if chat_id:
        chat = store.get_chat(chat_id)
        mine = chat and str(chat["owner_id"]) == viewer.user.id
        if not mine or str(chat["project_id"]) != viewer.project_id:
            raise api_error(404, "chat not found")
        sources = sources or store.load_sources(chat_id)
    return store.create_report(viewer.user.id, body.title, body.markdown, sources, chat_id=chat_id,
                               project_id=viewer.project_id)


@router.get("/{report_id}")
def get_report(report_id: UUID, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    return _report(report_id, viewer)


@router.patch("/{report_id}")
def patch_report(report_id: UUID, body: ReportPatch, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    _report(report_id, viewer, write=True)
    store.update_report(str(report_id), **body.model_dump(exclude_none=True))
    return store.get_report(str(report_id)) or {}


@router.post("/{report_id}/share")
def share_report(report_id: UUID, body: ShareBody, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    _report(report_id, viewer, write=True)
    store.update_report(str(report_id), shared_with=[str(u) for u in body.user_ids], shared_all=body.all)
    return store.get_report(str(report_id)) or {}


@router.delete("/{report_id}", status_code=204)
def delete_report(report_id: UUID, viewer: ProjectViewer = Depends(MEMBER)) -> None:
    _report(report_id, viewer, write=True)
    store.delete_report(str(report_id))


def _filename(title: str, ext: str) -> str:
    stem = "".join(c if c.isalnum() or c in "-_" else "-" for c in title.strip())[:60].strip("-") or "report"
    return f"{stem}.{ext}"


@router.get("/{report_id}/export")
def export_report(
    report_id: UUID,
    format: str = Query("md", pattern="^(md|bib|latex)$"),
    viewer: ProjectViewer = Depends(MEMBER),
) -> Response:
    rep = _report(report_id, viewer)
    srcs = rep.get("sources") or []
    papers = store.papers_by_id(sorted({str(s["paper_id"]) for s in srcs if s.get("paper_id")}),
                                str(rep["project_id"]))
    if format == "md":
        body, media, ext = (
            export.markdown(rep["markdown"], srcs, config.settings.public_base_url),
            "text/markdown",
            "md",
        )
    elif format == "bib":
        body, media, ext = export.bibtex(papers), "application/x-bibtex", "bib"
    else:
        body, media, ext = export.latex_zip(rep["markdown"], srcs, papers), "application/zip", "zip"
    disp = f'attachment; filename="{_filename(rep["title"], ext)}"'
    return Response(body, media_type=media, headers={"Content-Disposition": disp})
