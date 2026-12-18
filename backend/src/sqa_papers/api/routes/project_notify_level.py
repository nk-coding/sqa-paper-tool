"""A member's own watch level in a project (ADR 6 §3, docs/develop/notifications.md).

``GET``/``PUT /api/projects/{project_id}/notify-level``: members in person only. Agent tokens and share-link
visitors (signed in or not) are refused at the gate: a token has no inbox and the setting belongs to the
person (agent-parity row ``project.notify_level``, excluded).
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ... import db
from ...notify import watch
from ...projects.access import ProjectViewer, project_viewer
from ..errors import api_error

router = APIRouter(prefix="/projects/{project_id}", tags=["notifications"])

MEMBER_IN_PERSON = project_viewer("viewer", tokens_ok=False, guests_ok=False)


class LevelBody(BaseModel):
    level: Literal["all", "participating", "mentions", "off"]


def _member(viewer: ProjectViewer) -> str:
    if viewer.user is None:
        raise api_error(403, "only members have a watch level", "forbidden")
    return str(viewer.user.id)


@router.get("/notify-level")
def get_level(project_id: UUID, viewer: ProjectViewer = Depends(MEMBER_IN_PERSON)) -> dict:
    with db.connection() as conn:
        level = watch.level_of(conn, str(project_id), _member(viewer))
    if level is None:
        raise api_error(404, "you are not a member of this project", "not_found")
    return {"level": level}


@router.put("/notify-level")
def set_level(project_id: UUID, body: LevelBody, viewer: ProjectViewer = Depends(MEMBER_IN_PERSON)) -> dict:
    with db.connection() as conn:
        if not watch.set_level(conn, str(project_id), _member(viewer), body.level):
            raise api_error(404, "you are not a member of this project", "not_found")
    return {"level": body.level}
