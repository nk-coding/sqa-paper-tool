"""Personal project tags below ``/me`` (docs/develop/data-model.md, "Personal project tags").

The caller's own organisation of their project list, not a capability of any project: session only
(``current_user``), outside ``/projects/{project_id}``, so agent tokens and share-link guests never reach
them and no agent-parity row is needed. Nobody sees or changes another user's tags.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ... import db
from ...projects import tags
from ...projects.errors import ProjectError
from ..deps import User, current_user
from ..errors import api_error

router = APIRouter(prefix="/me", tags=["me"])


class TagBody(BaseModel):
    name: str = Field(min_length=1, max_length=tags.MAX_NAME)
    colour: str


class TagPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=tags.MAX_NAME)
    colour: str | None = None


class ProjectTagsBody(BaseModel):
    tag_ids: list[UUID] = Field(max_length=tags.MAX_TAGS)


def _error(exc: ProjectError):
    return api_error(exc.status, exc.detail, exc.code)


@router.get("/tags")
def list_tags(user: User = Depends(current_user)) -> list[dict]:
    with db.connection() as conn:
        return tags.list_tags(conn, user.id)


@router.post("/tags", status_code=201)
def create_tag(body: TagBody, user: User = Depends(current_user)) -> dict:
    try:
        with db.connection() as conn:
            return tags.create_tag(conn, user.id, body.name, body.colour)
    except ProjectError as exc:
        raise _error(exc) from exc


@router.patch("/tags/{tag_id}")
def update_tag(tag_id: UUID, body: TagPatch, user: User = Depends(current_user)) -> dict:
    """Rename and/or recolour one of the caller's tags."""
    try:
        with db.connection() as conn:
            return tags.update_tag(conn, user.id, str(tag_id), body.name, body.colour)
    except ProjectError as exc:
        raise _error(exc) from exc


@router.delete("/tags/{tag_id}", status_code=204)
def delete_tag(tag_id: UUID, user: User = Depends(current_user)) -> None:
    try:
        with db.connection() as conn:
            tags.delete_tag(conn, user.id, str(tag_id))
    except ProjectError as exc:
        raise _error(exc) from exc


@router.put("/projects/{project_id}/tags")
def set_project_tags(project_id: UUID, body: ProjectTagsBody,
                     user: User = Depends(current_user)) -> list[dict]:
    """Replace the caller's tags on a project they are a member of (404 otherwise)."""
    try:
        with db.connection() as conn:
            return tags.set_project_tags(conn, user.id, str(project_id), [str(t) for t in body.tag_ids])
    except ProjectError as exc:
        raise _error(exc) from exc
