"""Project references: the bibliography (sqa-refs.bib from the project's papers + user .bib),
unresolved ``\\cite`` keys and each paper's BibTeX entry (:mod:`sqa_papers.writing.paper_bib`).
Reads need the viewer role, changes the editor role (tokens: ``projects:write``)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ... import db
from ...writing import bib_move, paper_bib, refs
from ...writing.deps import EDITOR, VIEWER, access_errors
from ...writing.project import Who

router = APIRouter(prefix="/projects/{project_id}", tags=["writing"])


class BibAdd(BaseModel):
    paper_id: UUID | None = None
    identifier: str | None = Field(default=None, max_length=1000)  # added to the project's papers
    key: str | None = Field(default=None, max_length=100)  # the unresolved \cite key to assign


class PaperBibtex(BaseModel):
    text: str = Field(max_length=64 * 1024)
    rename_citations: bool = False  # a cited key changes only together with its \cite keys


class BibMove(BaseModel):
    keys: list[str] | None = Field(default=None, max_length=20_000)  # default: every paper of the file
    decisions: dict[str, str] = Field(default_factory=dict)  # key -> paper id | new | auto
    add_to_bibliography: bool = False  # load sqa-refs where the .bib is loaded; else papers are copied


@router.get("/bib/move/{file_id}")
def bib_move_plan(file_id: UUID, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return bib_move.plan(conn, who, str(file_id))


@router.post("/bib/move/{file_id}")
def bib_move_run(file_id: UUID, body: BibMove, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return bib_move.move(conn, who, str(file_id), keys=body.keys, decisions=body.decisions,
                             add_to_bibliography=body.add_to_bibliography)


@router.get("/bib")
def bibliography(who: Who = Depends(VIEWER)) -> list[dict]:
    with access_errors(), db.connection() as conn:
        return refs.entries(conn, who.project_id)


@router.post("/bib/add")
def add_to_bib(body: BibAdd, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return refs.add(conn, who.project_id, user_id=who.user_id,
                        paper_id=str(body.paper_id) if body.paper_id else None, identifier=body.identifier,
                        key=body.key, by_agent=bool(who.token_id))


@router.get("/bib/unresolved")
def unresolved_keys(who: Who = Depends(VIEWER)) -> list[dict]:
    with access_errors(), db.connection() as conn:
        return refs.unresolved(conn, who.project_id)


@router.get("/papers/{paper_id}/bibtex")
def paper_bibtex(paper_id: UUID, who: Who = Depends(VIEWER)) -> dict:
    with access_errors(), db.connection() as conn:
        return paper_bib.get(conn, who, str(paper_id))


@router.put("/papers/{paper_id}/bibtex")
def save_paper_bibtex(paper_id: UUID, body: PaperBibtex, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return paper_bib.save(conn, who, str(paper_id), body.text, rename_citations=body.rename_citations)
