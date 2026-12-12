"""Comment threads on project text. Reading: viewer; writing: commenter (own comments only;
the project owner may delete any). ``PUT …/threads/{tid}/anchor`` re-attaches a thread to a passage
(orphaned or fuzzy anchors; commenter)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ... import db
from ...writing import comments
from ...writing.deps import COMMENTER, VIEWER, Range, access_errors
from ...writing.project import Who

router = APIRouter(prefix="/projects/{project_id}", tags=["writing"])


class ThreadCreate(Range):
    body: str = Field(min_length=1, max_length=comments.MAX_BODY)


class CommentBody(BaseModel):
    body: str = Field(min_length=1, max_length=comments.MAX_BODY)


@router.get("/threads")
def list_threads(file_id: UUID | None = None, resolved: bool | None = None,
                 who: Who = Depends(VIEWER)) -> list[dict]:
    with access_errors(), db.connection() as conn:
        return comments.list_threads(conn, who.project_id, str(file_id) if file_id else None, resolved)


@router.post("/threads", status_code=201)
def create_thread(body: ThreadCreate, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return comments.create_thread(conn, who, body=body.body, **body.anchor_args())


@router.post("/threads/{thread_id}/comments", status_code=201)
def add_comment(thread_id: UUID, body: CommentBody, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return comments.add_comment(conn, who, str(thread_id), body.body)


@router.patch("/comments/{comment_id}")
def edit_comment(comment_id: UUID, body: CommentBody, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return comments.edit_comment(conn, who, str(comment_id), body.body)


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: UUID, who: Who = Depends(COMMENTER)) -> None:
    with access_errors(), db.connection() as conn:
        comments.delete_comment(conn, who, str(comment_id))


@router.put("/threads/{thread_id}/anchor")
def reattach_thread(thread_id: UUID, body: Range, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return comments.reattach(conn, who, str(thread_id), **body.anchor_args())


@router.post("/threads/{thread_id}/resolve")
def resolve_thread(thread_id: UUID, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return comments.set_resolved(conn, who, str(thread_id), True)


@router.post("/threads/{thread_id}/reopen")
def reopen_thread(thread_id: UUID, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return comments.set_resolved(conn, who, str(thread_id), False)
