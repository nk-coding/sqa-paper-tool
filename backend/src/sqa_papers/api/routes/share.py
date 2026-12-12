"""``GET /api/share/{token}``: what a share link opens (for the guest editor at ``/s/<token>``)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Request

from ... import db
from ...projects import share, store
from ...projects.access import ProjectViewer, audit, clean_guest_name
from ..errors import api_error

router = APIRouter(prefix="/share", tags=["share links"])


def share_token_gate(request: Request, token: str = Path(max_length=200)) -> dict:
    """Gate: the path token must be an active share link (404 otherwise, nothing else revealed)."""
    with db.connection() as conn:
        link = share.resolve_share_token(conn, token)
        if link is None:
            raise api_error(404, "this share link is invalid, expired or revoked", "invalid_share")
        project = store.require_project(conn, str(link["project_id"]))
        viewer = ProjectViewer(str(link["project_id"]), link["role"], None, share_link_id=str(link["id"]),
                               guest_name=clean_guest_name(request.headers.get("x-guest-name")))
        audit(conn, viewer, "GET /api/share/{token}")
    return {"project_id": str(project["id"]), "title": project["title"], "role": link["role"]}


share_token_gate.__auth_gate__ = True  # type: ignore[attr-defined]


@router.get("/{token}")
def open_share_link(link: dict = Depends(share_token_gate)) -> dict:
    return link
