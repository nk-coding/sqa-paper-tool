"""The lifetime excerpt budget of a project's confidential papers (ADR 3 §8): the owner lists who used
how much and resets a member's budget for a paper (``access.budget_resets``). Owner only; no tokens,
no share links."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ... import db
from ...access import budget, budget_resets
from ...access.common import AccessError
from ...projects.access import ProjectViewer, project_viewer
from ..errors import api_error

OWNER_ONLY = project_viewer("owner", tokens_ok=False, guests_ok=False)
router = APIRouter(prefix="/projects/{project_id}/excerpt-budgets", tags=["projects"])


class ResetBody(BaseModel):
    user_id: UUID
    paper_id: UUID


@router.get("")
def list_budgets(project_id: UUID, viewer: ProjectViewer = Depends(OWNER_ONLY)) -> dict:
    with db.connection() as conn:
        return {"share": budget.LIFETIME_SHARE, "usage": budget_resets.usage(conn, str(project_id))}


@router.post("/reset")
def reset_budget(project_id: UUID, body: ResetBody, viewer: ProjectViewer = Depends(OWNER_ONLY)) -> dict:
    try:
        with db.connection() as conn:
            return budget_resets.reset(conn, str(project_id), str(body.paper_id), str(body.user_id),
                                       viewer.user_id)
    except AccessError as exc:
        raise api_error(exc.status, exc.detail, exc.code) from exc
