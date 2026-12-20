"""Validation groups (ADR 2 §7, docs/develop/claim-verification.md#validation-groups).

Reading the groups, their progress and sign-off log: viewer (share-link guests too). Creating,
renaming, describing, reordering, deleting and assigning claims: editor (people and agent tokens with
``projects:write``). Signing off and revoking: people with the editor role only (``review.require_person``;
agent tokens, guests and the project chat agent get 403). The validation report: members and agent
tokens, never share-link guests (it quotes paper text); it lists confidential evidence without its
excerpt whoever exports it (ADR 10).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ... import db
from ...api.errors import api_error
from ...writing import groups, report_formats, review, validation_report
from ...writing.deps import EDITOR, VIEWER, access_errors
from ...writing.project import Who

router = APIRouter(prefix="/projects/{project_id}/validation-groups", tags=["writing"])


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=groups.MAX_NAME)
    description: str = Field(default="", max_length=groups.MAX_DESCRIPTION)


class GroupPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=groups.MAX_NAME)
    description: str | None = Field(default=None, max_length=groups.MAX_DESCRIPTION)
    position: int | None = Field(default=None, ge=0, le=10_000)


class Assign(BaseModel):
    claims: list[UUID] = Field(min_length=1, max_length=groups.MAX_ASSIGN)
    group_id: UUID | None = None


class SignOff(BaseModel):
    note: str = Field(default="", max_length=review.MAX_NOTE)
    # The group fingerprint the person saw (``group.fingerprint``); required to sign off, 409 ``moved``
    # when the group changed since (ADR 3 §6). Not needed to revoke.
    fingerprint: str | None = Field(default=None, max_length=64)


def _view(who: Who) -> dict:
    return {"external": who.is_external, "guest": who.is_guest}


@router.get("")
def list_groups(who: Who = Depends(VIEWER)) -> dict:
    """``{groups: [{id, name, description, position, progress, signoff, fingerprint}],
    ungrouped: <progress>}``."""
    with access_errors(), db.connection() as conn:
        return groups.list_groups(conn, who.project_id, **_view(who))


@router.post("", status_code=201)
def create_group(body: GroupCreate, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return groups.create(conn, who, body.name, body.description)


@router.post("/assign")
def assign_claims(body: Assign, who: Who = Depends(EDITOR)) -> dict:
    """Put claims into a group (``group_id`` null: ungroup them)."""
    with access_errors(), db.connection() as conn:
        return groups.assign(conn, who, [str(c) for c in body.claims],
                             str(body.group_id) if body.group_id else None)


@router.get("/report")
def export_report(group: UUID | None = None, format: str = Query("md", pattern="^(md|tex|html|zip)$"),
                  who: Who = Depends(VIEWER)) -> Response:
    """The validation report of one group or of all (excerpts of confidential evidence withheld).
    Share-link guests read no paper content, and the report quotes the cited excerpts: refused."""
    if who.is_guest:
        raise api_error(403, "share-link guests cannot export the validation report", "forbidden")
    with access_errors(), db.connection() as conn:
        report = validation_report.collect(conn, who.project_id, str(group) if group else None)
    name = report_formats.filename(report, format)
    return Response(report_formats.render(report, format), media_type=report_formats.MEDIA[format],
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.patch("/{group_id}")
def update_group(group_id: UUID, body: GroupPatch, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return groups.update(conn, who, str(group_id), name=body.name, description=body.description,
                             position=body.position)


@router.delete("/{group_id}", status_code=204)
def delete_group(group_id: UUID, who: Who = Depends(EDITOR)) -> None:
    with access_errors(), db.connection() as conn:
        groups.delete(conn, who, str(group_id))


@router.get("/{group_id}/log")
def signoff_log(group_id: UUID, who: Who = Depends(VIEWER)) -> list[dict]:
    with access_errors(), db.connection() as conn:
        return groups.log(conn, who.project_id, str(group_id))


@router.put("/{group_id}/signoff", response_model=None)
def sign_off(group_id: UUID, body: SignOff, who: Who = Depends(EDITOR)) -> dict | JSONResponse:
    """A person signs the group off: 409 with ``blocking`` (the members not verified) otherwise."""
    with access_errors():
        try:
            with db.connection() as conn:
                return groups.sign_off(conn, who, str(group_id), body.note, body.fingerprint)
        except groups.SignOffBlocked as exc:
            return _blocked(exc)


@router.delete("/{group_id}/signoff")
def revoke_signoff(group_id: UUID, body: SignOff | None = None, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return groups.revoke(conn, who, str(group_id), body.note if body else "")


def _blocked(exc: groups.SignOffBlocked) -> JSONResponse:
    return JSONResponse({"detail": exc.detail, "code": exc.code, "blocking": exc.blocking}, status_code=409)
