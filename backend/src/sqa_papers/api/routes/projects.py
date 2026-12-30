"""Writing projects: CRUD, members, share links and the project event stream (SSE).

Project routes are gated by ``projects.access.project_viewer(min_role)`` (members, share links,
agent tokens); listing and creating projects need a session.
"""

from __future__ import annotations

from functools import partial
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from ... import db
from ...chat.sse import SSE_HEADERS
from ...projects import access, auto_archive, copying, deletion, events, invitations, share, store, textdocs
from ...projects.access import ProjectViewer, project_viewer
from ...projects.errors import ProjectError
from ...ydocs import presence
from ..deps import User, current_user
from ..errors import api_error

VIEWER = project_viewer("viewer")
EDITOR = project_viewer("editor")

router = APIRouter(prefix="/projects", tags=["projects"])

OWNER_ONLY = project_viewer("owner", tokens_ok=False, guests_ok=False)


Template = Literal["article", "ieee", "acm", "lncs", "beamer", "thesis", "empty"]


class ProjectBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    template: Template = "article"  # ignored without manuscript
    manuscript: bool = True  # False: a "related work only" project (no files)
    description: str = Field(default="", max_length=2000)


class CopyBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ProjectPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    manuscript: bool | None = None  # true adds one from ``template``; false only while it has no files
    template: Template | None = None
    main_path: str | None = Field(default=None, max_length=512)
    engine: Literal["pdflatex", "xelatex", "lualatex"] | None = None
    settings: dict[str, Any] | None = None
    archived: bool | None = None
    # Owner only, never tokens; null switches it off (projects/auto_archive.py).
    auto_archive_days: int | None = Field(default=None, ge=auto_archive.MIN_DAYS, le=auto_archive.MAX_DAYS)


class MemberBody(BaseModel):
    role: Literal["editor", "commenter", "viewer"]


class ShareLinkBody(BaseModel):
    role: Literal["viewer", "commenter", "editor"]
    label: str = Field(default="", max_length=200)
    expires_days: int | None = Field(default=None, ge=1, le=share.LINK_DAYS)  # None: LINK_DAYS


def http_error(exc: ProjectError):
    return api_error(exc.status, exc.detail, exc.code)


@router.get("")
def list_projects(archived: bool = True, user: User = Depends(current_user)) -> list[dict]:
    with db.connection() as conn:
        return store.list_for_user(conn, user.id, include_archived=archived)


@router.post("", status_code=201)
def create_project(body: ProjectBody, user: User = Depends(current_user)) -> dict:
    try:
        with db.connection() as conn:
            row = store.create_project(conn, user.id, body.title, body.template,
                                       textdocs.make_actor("user", user_id=user.id),
                                       manuscript=body.manuscript, description=body.description)
            return store.to_api(row, "owner")
    except ProjectError as exc:
        raise http_error(exc) from exc


@router.get("/{project_id}")
def get_project(project_id: UUID, viewer: ProjectViewer = Depends(VIEWER)) -> dict:
    with db.connection() as conn:
        out = store.to_api(store.require_project(conn, str(project_id)), viewer.role)
    out["guest_name"] = viewer.guest_name
    return out


def _check_lifecycle(viewer: ProjectViewer, fields: dict) -> None:
    """The project's lifecycle is its people's (docs/develop/agent-parity.md): tokens neither archive nor
    set automatic archiving; automatic archiving is the owner's alone."""
    if viewer.token_id and {"archived", "auto_archive_days"} & fields.keys():
        raise api_error(403, "agent tokens cannot archive a project or set automatic archiving", "forbidden")
    if "auto_archive_days" in fields and viewer.role != "owner":
        raise api_error(403, "only the owner sets automatic archiving", "forbidden")


@router.patch("/{project_id}")
def patch_project(project_id: UUID, body: ProjectPatch,
                  viewer: ProjectViewer = Depends(EDITOR)) -> dict:
    fields = body.model_dump(exclude_unset=True)
    _check_lifecycle(viewer, fields)
    manuscript, template = fields.pop("manuscript", None), fields.pop("template", None)
    try:
        with db.connection() as conn:
            if manuscript is not None:
                actor = viewer.actor()
                store.set_manuscript(conn, str(project_id), manuscript, template, actor)
                fields["manuscript"] = manuscript  # announced below, not a column patch
            row = store.update_project(conn, str(project_id), fields)
            events.publish(conn, str(project_id), "project", {"fields": sorted(fields)})
            return store.to_api(row, viewer.role)
    except ProjectError as exc:
        raise http_error(exc) from exc


class ReviewRuleBody(BaseModel):
    review_rule: Literal["relaxed", "non_author_signoff", "strict"]


@router.put("/{project_id}/review-rule")
def set_review_rule(project_id: UUID, body: ReviewRuleBody,
                    viewer: ProjectViewer = Depends(OWNER_ONLY)) -> dict:
    """The four-eyes rule of verification and sign-off (ADR 3 §5): the owner only, in person."""
    from ...writing import four_eyes

    with db.connection() as conn:
        four_eyes.set_rule(conn, str(project_id), body.review_rule)
        events.publish(conn, str(project_id), "project", {"fields": ["review_rule"]})
        return store.to_api(store.require_project(conn, str(project_id)), viewer.role)


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: UUID, viewer: ProjectViewer = Depends(OWNER_ONLY)) -> None:
    """Gone for everyone when this returns; the worker removes its rows (``projects.deletion``)."""
    with db.connection() as conn:
        deletion.request(conn, str(project_id))


@router.get("/{project_id}/members")
def list_members(project_id: UUID, viewer: ProjectViewer = Depends(VIEWER)) -> list[dict]:
    """Members with roles; share-link guests get display names only (ADR 3 §9)."""
    with db.connection() as conn:
        members = store.list_members(conn, str(project_id))
    if viewer.share_link_id:
        return [{"display_name": m["display_name"]} for m in members]
    return members


@router.get("/{project_id}/member-candidates")
def member_candidates(project_id: UUID, q: str = Query(min_length=2, max_length=100),
                      viewer: ProjectViewer = Depends(OWNER_ONLY)) -> list[dict]:
    """Users the owner may add: ``[{id, username, display_name}]``, at most 10, never other user data."""
    if len(q.strip()) < 2:
        raise api_error(422, "type at least two characters", "query_too_short")
    with db.connection() as conn:
        return store.member_candidates(conn, str(project_id), q)


_COPIER = OWNER_ONLY  # ADR 3 §7: only owners copy a project


@router.post("/{project_id}/copy", status_code=201)
def copy_project(project_id: UUID, body: CopyBody, viewer: ProjectViewer = Depends(_COPIER)) -> dict:
    """A copy owned by the caller, who owns the original (files, references, claims; no members, links or
    comments; confidential papers and sources stay locked confidential, reviews are not current)."""
    user = viewer.user
    assert user is not None  # guests_ok=False: always a signed-in owner
    try:
        with db.connection() as conn:
            row = copying.copy_project(conn, str(project_id), user.id, body.title,
                                       textdocs.make_actor("user", user_id=user.id))
            return store.to_api(row, "owner")
    except ProjectError as exc:
        raise http_error(exc) from exc


@router.put("/{project_id}/members/{user_id}")
def put_member(project_id: UUID, user_id: UUID, body: MemberBody,
               viewer: ProjectViewer = Depends(OWNER_ONLY)) -> list[dict]:
    try:
        with db.connection() as conn:
            invitations.require_member(conn, str(project_id), str(user_id))  # adding = inviting
            share.revoke_links_of_member(conn, str(project_id), str(user_id), body.role)
            store.set_member(conn, str(project_id), str(user_id), body.role)
            events.publish(conn, str(project_id), "members", {"user_id": str(user_id), "role": body.role})
            events.publish_access(conn, str(project_id), user_id=user_id)
            return store.list_members(conn, str(project_id))
    except ProjectError as exc:
        raise http_error(exc) from exc


@router.delete("/{project_id}/members/{user_id}", status_code=204)
def delete_member(project_id: UUID, user_id: UUID, viewer: ProjectViewer = Depends(OWNER_ONLY)) -> None:
    try:
        with db.connection() as conn:
            share.revoke_links_of_member(conn, str(project_id), str(user_id), None)
            store.remove_member(conn, str(project_id), str(user_id))
            events.publish(conn, str(project_id), "members", {"user_id": str(user_id), "role": None})
            events.publish_access(conn, str(project_id), user_id=user_id)
    except ProjectError as exc:
        raise http_error(exc) from exc


_SHARE_MANAGER = project_viewer("editor", tokens_ok=False, guests_ok=False)


@router.get("/{project_id}/share-links")
def list_share_links(project_id: UUID, viewer: ProjectViewer = Depends(_SHARE_MANAGER)) -> list[dict]:
    with db.connection() as conn:
        return share.list_links(conn, str(project_id), viewer.role, viewer.user_id)


@router.post("/{project_id}/share-links", status_code=201)
def create_share_link(project_id: UUID, body: ShareLinkBody,
                      viewer: ProjectViewer = Depends(_SHARE_MANAGER)) -> dict:
    """Editors create view and comment links, only the owner edit links; every link expires."""
    try:
        with db.connection() as conn:
            return share.create_link(conn, str(project_id), body.role, body.label, body.expires_days,
                                     viewer.user_id, creator_role=viewer.role)
    except ProjectError as exc:
        raise http_error(exc) from exc


@router.post("/{project_id}/share-links/{link_id}/renew")
def renew_share_link(project_id: UUID, link_id: UUID,
                     viewer: ProjectViewer = Depends(_SHARE_MANAGER)) -> dict:
    """Valid for ``share.LINK_DAYS`` from now (owner; the creator of a view or comment link)."""
    try:
        with db.connection() as conn:
            return share.renew_link(conn, str(project_id), str(link_id), viewer.role, viewer.user_id)
    except ProjectError as exc:
        raise http_error(exc) from exc


@router.delete("/{project_id}/share-links/{link_id}", status_code=204)
def revoke_share_link(project_id: UUID, link_id: UUID,
                      viewer: ProjectViewer = Depends(_SHARE_MANAGER)) -> None:
    try:
        with db.connection() as conn:
            share.revoke_link(conn, str(project_id), str(link_id))
    except ProjectError as exc:
        raise http_error(exc) from exc


@router.get("/{project_id}/events")
async def project_events(project_id: UUID, request: Request,
                         viewer: ProjectViewer = Depends(VIEWER)) -> StreamingResponse:
    """SSE: ``event: <type>`` frames for files, build, comments, claims, suggestions, refs, git, members,
    project and presence (the first frame after ``retry`` is the current presence list).

    The stream re-checks the viewer every ~30 s and on access changes and ends once access is
    gone; concurrent streams are capped per viewer and per project (429).
    """
    try:
        sub = events.hub().subscribe(str(project_id), viewer.identity)
    except events.TooManyStreams as exc:
        raise api_error(429, str(exc), "too_many_streams") from None
    recheck = partial(access.recheck, str(project_id), access.credentials_from_request(request))
    initial = partial(presence.snapshot, str(project_id))
    return StreamingResponse(events.sse_stream(str(project_id), sub=sub, recheck=recheck, initial=initial),
                             media_type="text/event-stream", headers=SSE_HEADERS,
                             background=BackgroundTask(sub.close))
