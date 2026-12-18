"""The caller's in-app inbox below ``/me`` (ADR 6 §4, docs/develop/notifications.md).

Session only (``current_user``), outside ``/projects/{project_id}``: agent tokens and share-link guests
never reach it, and nobody sees another person's notifications.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ... import db
from ...notify import inbox
from ..deps import User, current_user

router = APIRouter(prefix="/me", tags=["me"])


class ReadBody(BaseModel):
    ids: list[UUID] | None = Field(default=None, max_length=500)  # none: every notification
    all: bool = False


@router.get("/notifications")
def list_notifications(unread: bool = False, limit: int = Query(default=50, ge=1, le=inbox.MAX_LIMIT),
                       before: datetime | None = None, user: User = Depends(current_user)) -> dict:
    with db.connection() as conn:
        return inbox.list_for(conn, user.id, unread_only=unread, limit=limit,
                              before=before.isoformat() if before else None)


@router.post("/notifications/read")
def mark_read(body: ReadBody, user: User = Depends(current_user)) -> dict:
    """Mark ``ids`` read, or with ``all`` every notification; the unread count after it."""
    ids = None if body.all else [str(i) for i in body.ids or []]
    with db.connection() as conn:
        inbox.mark_read(conn, user.id, ids)
        return {"unread": inbox.unread(conn, user.id)}
