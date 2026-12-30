"""Agent tokens: created inside a project, they see only that project.

- ``/projects/{id}/tokens``: the caller's tokens of the project; create (role ≥ editor, secret shown
  once), revoke (the token's user or the project owner), call log.
- ``/tokens``: the caller's tokens across all projects with the project title, read-only (global
  settings). Legacy user-wide tokens show without a project; they are revoked and never work again.

Only signed-in members manage tokens: agent tokens and share-link guests get 403.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ... import db
from ...auth import tokens
from ...projects.access import ProjectViewer, project_viewer
from ..deps import User, current_user
from ..errors import api_error

router = APIRouter(tags=["tokens"])

_MEMBER = project_viewer("viewer", tokens_ok=False, guests_ok=False)
_EDITOR = project_viewer("editor", tokens_ok=False, guests_ok=False)
_COLS = ", ".join("t." + c.strip() for c in tokens.TOKEN_COLS.split(","))


class CreateToken(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    scopes: list[str] = ["read"]
    expires_days: int | None = Field(default=None, ge=1, le=3650)


def _project_token(conn, token_id: UUID, viewer: ProjectViewer) -> dict:
    """A token of this project that the caller may manage: their own, or any if they own the project."""
    row = conn.execute(f"SELECT {_COLS}, t.user_id FROM api_tokens t WHERE t.id = %s AND t.project_id = %s",
                       (str(token_id), viewer.project_id)).fetchone()
    mine = row is not None and viewer.user is not None and str(row["user_id"]) == viewer.user.id
    if row is None or not (mine or viewer.role == "owner"):
        raise api_error(404, "no such token")
    return row


@router.get("/tokens")
def list_all_tokens(user: User = Depends(current_user)) -> list[dict]:
    """All agent tokens of the caller with their project's title (read-only overview)."""
    with db.connection() as conn:
        rows = conn.execute(
            f"SELECT {_COLS}, p.title AS project_title FROM api_tokens t"
            " LEFT JOIN projects p ON p.id = t.project_id WHERE t.user_id = %s AND t.kind = 'agent'"
            " AND p.deleted_at IS NULL"
            " ORDER BY t.created_at DESC",
            (user.id,),
        ).fetchall()
    return [{**tokens.public_token(r), "project_title": r["project_title"]} for r in rows]


@router.get("/projects/{project_id}/tokens")
def list_tokens(viewer: ProjectViewer = Depends(_MEMBER)) -> list[dict]:
    with db.connection() as conn:
        rows = conn.execute(
            f"SELECT {_COLS} FROM api_tokens t WHERE t.user_id = %s AND t.project_id = %s"
            " ORDER BY t.created_at DESC",
            (viewer.user.id, viewer.project_id),
        ).fetchall()
    return [tokens.public_token(r) for r in rows]


@router.post("/projects/{project_id}/tokens", status_code=201)
def create_token(body: CreateToken, viewer: ProjectViewer = Depends(_EDITOR)) -> dict:
    try:
        return tokens.create_token(viewer.user.id, body.name.strip(), body.scopes, body.expires_days,
                                   project_id=viewer.project_id)
    except tokens.TokenLimitError as exc:
        raise api_error(409, str(exc), "token_limit") from exc
    except ValueError as exc:
        raise api_error(400, str(exc), "bad_scopes") from exc


@router.delete("/projects/{project_id}/tokens/{token_id}")
def revoke_token(token_id: UUID, viewer: ProjectViewer = Depends(_MEMBER)) -> dict:
    with db.connection() as conn:
        _project_token(conn, token_id, viewer)
        conn.execute(
            "UPDATE api_tokens SET revoked_at = coalesce(revoked_at, now()) WHERE id = %s", (str(token_id),)
        )
    return {"ok": True}


@router.get("/projects/{project_id}/tokens/{token_id}/calls")
def token_calls(
    token_id: UUID,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    viewer: ProjectViewer = Depends(_MEMBER),
) -> list[dict]:
    with db.connection() as conn:
        _project_token(conn, token_id, viewer)
        rows = conn.execute(
            "SELECT id, at, tool, paper_id, item_key, chars_returned, status, detail FROM audit_log"
            " WHERE token_id = %s ORDER BY at DESC LIMIT %s OFFSET %s",
            (str(token_id), limit, offset),
        ).fetchall()
    for r in rows:
        r["paper_id"] = str(r["paper_id"]) if r["paper_id"] else None
    return rows
