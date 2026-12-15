"""Project invitations (ADR 3 §11): the owner invites, the invitee accepts or declines.

Owner side below ``/projects/{id}/invitations`` (session only, like the member routes); invitee side
below ``/invitations`` (the caller's own, session only). Tokens and share-link guests get neither:
inviting widens access, accepting is personal (docs/develop/agent-parity.md).
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ... import db
from ...projects import invitations
from ...projects.access import ProjectViewer, project_viewer
from ...projects.errors import ProjectError
from ..deps import User, current_user
from ..errors import api_error

router = APIRouter(tags=["invitations"])

OWNER_ONLY = project_viewer("owner", tokens_ok=False, guests_ok=False)


class InvitationBody(BaseModel):
    user_id: UUID
    role: Literal["editor", "commenter", "viewer"]


def _error(exc: ProjectError):
    return api_error(exc.status, exc.detail, exc.code)


@router.get("/projects/{project_id}/invitations")
def list_project_invitations(project_id: UUID, viewer: ProjectViewer = Depends(OWNER_ONLY)) -> list[dict]:
    with db.connection() as conn:
        return invitations.list_for_project(conn, str(project_id))


@router.post("/projects/{project_id}/invitations", status_code=201)
def invite(project_id: UUID, body: InvitationBody, viewer: ProjectViewer = Depends(OWNER_ONLY)) -> dict:
    assert viewer.user is not None  # guests_ok=False, tokens_ok=False: a signed-in owner
    try:
        with db.connection() as conn:
            return invitations.invite(conn, str(project_id), str(body.user_id), body.role, viewer.user.id)
    except ProjectError as exc:
        raise _error(exc) from exc


@router.delete("/projects/{project_id}/invitations/{invitation_id}", status_code=204)
def withdraw(project_id: UUID, invitation_id: UUID, viewer: ProjectViewer = Depends(OWNER_ONLY)) -> None:
    try:
        with db.connection() as conn:
            invitations.withdraw(conn, str(project_id), str(invitation_id))
    except ProjectError as exc:
        raise _error(exc) from exc


@router.get("/invitations")
def my_invitations(user: User = Depends(current_user)) -> list[dict]:
    with db.connection() as conn:
        return invitations.list_for_user(conn, user.id)


@router.post("/invitations/{invitation_id}/accept")
def accept(invitation_id: UUID, user: User = Depends(current_user)) -> dict:
    """Join the project; returns it with the caller's new role."""
    try:
        with db.connection() as conn:
            return invitations.accept(conn, str(invitation_id), user.id)
    except ProjectError as exc:
        raise _error(exc) from exc


@router.post("/invitations/{invitation_id}/decline", status_code=204)
def decline(invitation_id: UUID, user: User = Depends(current_user)) -> None:
    try:
        with db.connection() as conn:
            invitations.decline(conn, str(invitation_id), user.id)
    except ProjectError as exc:
        raise _error(exc) from exc
