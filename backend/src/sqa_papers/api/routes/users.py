"""Account administration (admin only)."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ...auth import users
from ..deps import require_admin
from ..errors import api_error

router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(require_admin)])


class CreateUser(BaseModel):
    username: str
    password: str
    display_name: str = ""
    role: Literal["admin", "member"] = "member"


class UpdateUser(BaseModel):
    display_name: str | None = None
    role: Literal["admin", "member"] | None = None
    disabled: bool | None = None
    password: str | None = None


@router.get("")
def list_users() -> list[dict]:
    return users.list_users()


@router.post("", status_code=201)
def create_user(body: CreateUser) -> dict:
    try:
        return users.create_user(body.username, body.password, body.display_name, body.role)
    except users.UserError as exc:
        raise api_error(400, str(exc)) from exc


@router.patch("/{user_id}")
def update_user(user_id: str, body: UpdateUser) -> dict:
    try:
        row = users.update_user(user_id, body.model_dump(exclude_none=True))
    except users.UserError as exc:
        raise api_error(400, str(exc)) from exc
    if row is None:
        raise api_error(404, "no such user")
    return row
