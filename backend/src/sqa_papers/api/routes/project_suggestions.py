"""Suggestions (pending edits): list (viewer), propose by the form or by typing with track changes on
(commenter), revise or withdraw one's own (its author), accept, reject — one by one or all at once —
or re-attach to a passage (editor). Accepting a suggestion whose text changed meanwhile marks it
``stale`` → 409. External callers (agent tokens, guests) get no rationale of the project agent: it
may quote library papers."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ... import db
from ...api.errors import api_error
from ...writing import suggestions, tracked
from ...writing.deps import COMMENTER, EDITOR, VIEWER, Range, access_errors
from ...writing.project import Who

router = APIRouter(prefix="/projects/{project_id}/suggestions", tags=["writing"])


class SuggestionCreate(Range):
    replacement: str = Field(default="", max_length=suggestions.MAX_REPLACEMENT)
    rationale: str = Field(default="", max_length=5000)
    tracked: bool = False


class SuggestionRevise(BaseModel):
    """The author's new version: a replacement and optionally a new range (``file_id`` + offsets or
    relative positions)."""

    replacement: str = Field(default="", max_length=suggestions.MAX_REPLACEMENT)
    file_id: UUID | None = None
    start: int | None = Field(default=None, ge=0)
    end: int | None = Field(default=None, ge=0)
    rel_start: str | None = Field(default=None, max_length=4096)
    rel_end: str | None = Field(default=None, max_length=4096)


class DecideAll(BaseModel):
    decision: str = Field(pattern="^(accept|reject)$")
    file_id: UUID | None = None
    author: str | None = Field(default=None, max_length=64)


@router.get("")
def list_suggestions(status: str | None = "pending", who: Who = Depends(VIEWER)) -> list[dict]:
    with access_errors(), db.connection() as conn:
        return suggestions.list_suggestions(conn, who.project_id, status or None, external=who.is_external,
                                        own=suggestions.own_of(who))


@router.post("", status_code=201)
def create_suggestion(body: SuggestionCreate, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return suggestions.create(conn, who, replacement=body.replacement, rationale=body.rationale,
                                  author_kind="user", tracked=body.tracked, **body.anchor_args())


@router.post("/decide-all")
def decide_all(body: DecideAll, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return tracked.decide_all(conn, who, body.decision, author=body.author,
                                  file_id=str(body.file_id) if body.file_id else None)


@router.patch("/{suggestion_id}")
def revise(suggestion_id: UUID, body: SuggestionRevise, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return tracked.revise(conn, who, str(suggestion_id), replacement=body.replacement,
                              file_id=str(body.file_id) if body.file_id else None, start=body.start,
                              end=body.end, rel_start=body.rel_start, rel_end=body.rel_end)


@router.delete("/{suggestion_id}", status_code=204)
def withdraw(suggestion_id: UUID, who: Who = Depends(COMMENTER)) -> None:
    with access_errors(), db.connection() as conn:
        tracked.withdraw(conn, who, str(suggestion_id))


@router.post("/{suggestion_id}/accept")
def accept(suggestion_id: UUID, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        outcome = suggestions.accept(conn, who, str(suggestion_id))
        result = suggestions.get(conn, who.project_id, str(suggestion_id), external=who.is_external,
                                        own=suggestions.own_of(who))
    if outcome == "stale":  # raised after the commit, so the stale mark is kept
        raise api_error(409, "the text changed since the suggestion was made", "stale")
    return result


@router.post("/{suggestion_id}/reject")
def reject(suggestion_id: UUID, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        suggestions.reject(conn, who, str(suggestion_id))
        return suggestions.get(conn, who.project_id, str(suggestion_id), external=who.is_external,
                                        own=suggestions.own_of(who))


@router.put("/{suggestion_id}/anchor")
def reattach(suggestion_id: UUID, body: Range, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return suggestions.reattach(conn, who, str(suggestion_id), **body.anchor_args())
