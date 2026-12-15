"""Chats of a project (``/projects/{id}/chats``): members only, private to their owner unless
``shared`` (then readable by the project's members); turns stream as SSE. The scope is the project's
papers (confidential ones included: the chat is internal); the project tools join when the project
has a manuscript. A turn may only name an allow-listed model and is refused (429 ``chat_turn_limit``)
beyond the user's turn limits (``chat.limits``, ADR 3 §12)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ... import db
from ...access.common import AccessError
from ...chat import engine, limits, store
from ...chat import graph as chat_graph
from ...chat.sse import sse_response
from ...projects.access import ProjectViewer, project_viewer
from ..errors import api_error

MEMBER = project_viewer("viewer", tokens_ok=False, guests_ok=False)
router = APIRouter(prefix="/projects/{project_id}/chats", tags=["chats"])


class ChatCreate(BaseModel):
    title: str = Field(default="", max_length=300)
    paper_ids: list[UUID] = Field(default_factory=list, max_length=500)  # optional: narrow the scope
    lang: str = Field(default="en", max_length=8)


class ChatPatch(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    shared: bool | None = None


class SelectionContext(BaseModel):
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    text: str = Field(default="", max_length=20000)


class MessageContext(BaseModel):
    """What the user attached to a turn: the open manuscript file (+ selection) or the open paper
    (+ item). Only a note for the agent; it never widens the chat's scope."""

    file: str | None = Field(default=None, max_length=500)
    selection: SelectionContext | None = None
    paper_id: UUID | None = None
    item_key: str | None = Field(default=None, max_length=200)


class MessageBody(BaseModel):
    message: str = Field(default="", max_length=20000)
    lang: str | None = Field(default=None, max_length=8)
    model: str | None = Field(default=None, max_length=200)
    thinking: bool | None = None
    answers: dict[str, str | list[str] | None] | None = None
    context: MessageContext | None = None


def _chat(chat_id: UUID, viewer: ProjectViewer, write: bool = False) -> dict:
    chat = store.get_chat(str(chat_id))
    if not chat or str(chat["project_id"]) != viewer.project_id:
        raise api_error(404, "chat not found")
    own = str(chat["owner_id"]) == viewer.user.id
    if not own and (write or not chat.get("shared")):
        raise api_error(404, "chat not found")
    return chat


@router.get("")
def list_chats(viewer: ProjectViewer = Depends(MEMBER)) -> list[dict]:
    return store.list_chats(viewer.user.id, viewer.project_id)


@router.post("", status_code=201)
def create_chat(body: ChatCreate, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    wanted = [str(p) for p in body.paper_ids]
    if wanted:
        with db.connection() as conn:
            held = {str(r["paper_id"]) for r in conn.execute(
                "SELECT paper_id FROM project_papers WHERE project_id = %s AND paper_id = ANY(%s::uuid[])",
                (viewer.project_id, wanted)).fetchall()}
        if held != set(wanted):
            raise api_error(400, "every paper of a chat must be a paper of the project", "invalid")
    return store.create_chat(viewer.user.id, viewer.project_id, body.title, body.lang, wanted)


@router.get("/{chat_id}")
def get_chat(chat_id: UUID, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    chat = _chat(chat_id, viewer)
    return {
        **chat,
        "turns": store.list_turns(str(chat_id)),
        "sources": store.load_sources(str(chat_id)),
        "running": engine.is_running(str(chat_id)),
    }


@router.get("/{chat_id}/sources")
def chat_sources(chat_id: UUID, viewer: ProjectViewer = Depends(MEMBER)) -> list[dict]:
    _chat(chat_id, viewer)
    return store.load_sources(str(chat_id))


@router.patch("/{chat_id}")
def patch_chat(chat_id: UUID, body: ChatPatch, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    _chat(chat_id, viewer, write=True)
    store.update_chat(str(chat_id), **body.model_dump(exclude_none=True))
    return store.get_chat(str(chat_id)) or {}


@router.delete("/{chat_id}", status_code=204)
def delete_chat(chat_id: UUID, viewer: ProjectViewer = Depends(MEMBER)) -> None:
    _chat(chat_id, viewer, write=True)
    engine.stop(str(chat_id))
    store.delete_chat(str(chat_id))
    chat_graph.forget(str(chat_id))


@router.post("/{chat_id}/messages")
def post_message(chat_id: UUID, body: MessageBody, viewer: ProjectViewer = Depends(MEMBER)):
    chat = _chat(chat_id, viewer, write=True)
    if not body.message.strip() and not body.answers:
        raise api_error(400, "message is empty")
    sel = body.context.selection if body.context else None
    if sel and sel.end_line < sel.start_line:
        raise api_error(422, "the selection ends before it starts")
    if not limits.model_allowed(body.model):
        raise api_error(422, "this model is not offered for chats", "model_not_allowed")
    answers = {
        k: (", ".join(v) if isinstance(v, list) else v) for k, v in (body.answers or {}).items()
    } or None
    try:
        slot = limits.admit_turn(viewer.user.id)
    except AccessError as exc:
        raise api_error(exc.status, exc.detail, exc.code) from exc
    return sse_response(limits.holding_slot(
        engine.run_turn_events(
            chat,
            body.message.strip(),
            lang=body.lang,
            model=body.model,
            thinking=body.thinking,
            answers=answers,
            context=body.context.model_dump(mode="json", exclude_none=True) if body.context else None,
        ),
        slot,
    ))


@router.post("/{chat_id}/cancel")
def cancel(chat_id: UUID, viewer: ProjectViewer = Depends(MEMBER)) -> dict:
    _chat(chat_id, viewer, write=True)
    return {"stopped": engine.stop(str(chat_id))}
