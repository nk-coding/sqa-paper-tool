"""Suggestions (pending edits): list (viewer), propose in suggest mode (commenter), accept, reject or
re-attach to a passage (editor). Accepting a suggestion whose text changed meanwhile marks it
``stale`` → 409. External callers (agent tokens, guests) get no rationale of the project agent: it
may quote library papers."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import Field

from ... import db
from ...api.errors import api_error
from ...writing import suggestions
from ...writing.deps import COMMENTER, EDITOR, VIEWER, Range, access_errors
from ...writing.project import Who

router = APIRouter(prefix="/projects/{project_id}/suggestions", tags=["writing"])


class SuggestionCreate(Range):
    replacement: str = Field(default="", max_length=suggestions.MAX_REPLACEMENT)
    rationale: str = Field(default="", max_length=5000)


@router.get("")
def list_suggestions(status: str | None = "pending", who: Who = Depends(VIEWER)) -> list[dict]:
    with access_errors(), db.connection() as conn:
        return suggestions.list_suggestions(conn, who.project_id, status or None, external=who.is_external)


@router.post("", status_code=201)
def create_suggestion(body: SuggestionCreate, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return suggestions.create(conn, who, replacement=body.replacement, rationale=body.rationale,
                                  author_kind="user", **body.anchor_args())


@router.post("/{suggestion_id}/accept")
def accept(suggestion_id: UUID, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        outcome = suggestions.accept(conn, who, str(suggestion_id))
        result = suggestions.get(conn, who.project_id, str(suggestion_id), external=who.is_external)
    if outcome == "stale":  # raised after the commit, so the stale mark is kept
        raise api_error(409, "the text changed since the suggestion was made", "stale")
    return result


@router.post("/{suggestion_id}/reject")
def reject(suggestion_id: UUID, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        suggestions.reject(conn, who, str(suggestion_id))
        return suggestions.get(conn, who.project_id, str(suggestion_id), external=who.is_external)


@router.put("/{suggestion_id}/anchor")
def reattach(suggestion_id: UUID, body: Range, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return suggestions.reattach(conn, who, str(suggestion_id), **body.anchor_args())
