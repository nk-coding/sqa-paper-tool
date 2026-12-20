"""Project-wide search (viewer) and replace (editor) for the editor's search panel.

See ``projects.search`` for the matching rules and limits. Tokens and guests search
sqa-refs.bib as it leaves the platform (``writing.refs.left_out``). A replace publishes a ``files``
event (``action: "replaced"``); the text itself reaches open editors as live updates.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ... import db
from ...projects import search as S
from ...projects.access import ProjectViewer, project_viewer
from ...projects.errors import ProjectError
from ...writing import agent
from ...writing.project import Who
from ..errors import api_error

VIEWER = project_viewer("viewer")
EDITOR = project_viewer("editor")

router = APIRouter(prefix="/projects/{project_id}", tags=["project search"])


class ReplaceBody(BaseModel):
    q: str = Field(min_length=1, max_length=S.MAX_QUERY)
    regex: bool = False
    case: bool = False
    word: bool = False
    include: str = Field(default="", max_length=S.MAX_GLOBS)
    exclude: str = Field(default="", max_length=S.MAX_GLOBS)
    replacement: str = Field(default="", max_length=S.MAX_REPLACEMENT)
    files: list[UUID] | None = Field(default=None, max_length=10_000)
    expected_counts: dict[UUID, int] | None = None
    match_from: int | None = Field(default=None, ge=0)

    def query(self) -> S.Query:
        return S.Query(q=self.q, regex=self.regex, case=self.case, word=self.word,
                       include=self.include, exclude=self.exclude)

    def target(self) -> S.Target:
        files = frozenset(map(str, self.files)) if self.files is not None else None
        expected = {str(k): v for k, v in self.expected_counts.items()} if self.expected_counts else None
        if self.match_from is not None and (files is None or len(files) != 1):
            raise api_error(422, "match_from needs exactly one file in files")
        return S.Target(files=files, expected=expected, match_from=self.match_from)


def _search(pid: str, query: S.Query, who: Who) -> dict:
    with db.connection() as conn:
        return agent.search_files(conn, pid, query, external=who.is_external, guest=who.hides_confidential)


def _replace(pid: str, body: ReplaceBody, target: S.Target, viewer: ProjectViewer) -> dict:
    with db.connection() as conn:
        return agent.replace_files(conn, pid, body.query(), body.replacement, viewer.actor(), target)


@router.get("/search")
async def search_project(project_id: UUID, q: str, regex: bool = False, case: bool = False,
                         word: bool = False, include: str = "", exclude: str = "",
                         viewer: ProjectViewer = Depends(VIEWER)) -> dict:
    """Matches grouped by file (offsets in UTF-16 code units, lines 1-based), capped."""
    query = S.Query(q=q, regex=regex, case=case, word=word, include=include, exclude=exclude)
    try:
        return await run_in_threadpool(_search, str(project_id), query, Who.of(viewer))
    except ProjectError as exc:
        raise api_error(exc.status, exc.detail, exc.code) from exc


@router.post("/replace")
async def replace_in_project(project_id: UUID, body: ReplaceBody,
                             viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    """Replace the matches (all files or none); 409 when ``expected_counts`` no longer hold."""
    target = body.target()
    try:
        return await run_in_threadpool(_replace, str(project_id), body, target, viewer)
    except ProjectError as exc:
        raise api_error(exc.status, exc.detail, exc.code) from exc
