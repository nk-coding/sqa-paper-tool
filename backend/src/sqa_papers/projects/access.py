"""Who may do what in a project: members (session), share links (guests) and agent tokens.

Resolution order for one request:

1. ``Authorization: Bearer sqa_pat_…`` — an agent token acting as its user, valid only for the
   project it was created in (other projects answer 404). It needs scope ``projects:read``
   (viewer-level) or ``projects:write`` (its user's membership role); with only
   ``projects:read`` the role is capped at ``viewer``. No fallback to other credentials.
2. Session cookie of a project member — the membership role (a member who also sends a share token
   keeps it).
3. Share token (``X-Share-Token`` header or ``?share=``) — the link's role
   (``viewer``/``commenter``/``editor``, ``share.LINK_ROLES``); the guest name comes URI-encoded in
   ``X-Guest-Name`` (``?guest=`` for websockets). A share-link visitor is a **guest** whether or not
   it is signed in (ADR 3 §1, ``access.common.is_external``): the link's role, but no confidential
   material and no person-only acts. A signed-in visitor keeps its account as author
   (``user``, origin ``guest``, ``share_link_id``).

Admins get **no** implicit access: like everybody else they see a project only as a member.
Non-members (and links of other projects) get 404 so project ids are not probeable; missing
credentials get 401. Share-link and agent-token access is written to ``audit_log``.

``project_viewer(min_role)`` is a route gate: it carries ``__auth_gate__`` so the closed-by-default
route test (tests/test_core_every_route_is_guarded.py) accepts it.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import unquote
from uuid import UUID

from fastapi import HTTPException, Request

from .. import db
from ..access import audit as audit_log
from ..access.common import is_external, is_guest, origin_of
from ..auth import sessions, tokens
from ..auth.deps import bearer_token
from ..auth.models import Principal, User, current_principal_var, current_user_var
from ..config import settings
from . import textdocs
from .registry import ROLES, member_role, project_exists, role_rank
from .share import resolve_share_token  # noqa: F401 - part of this module's contract

log = logging.getLogger(__name__)

MAX_GUEST_NAME = 80


@dataclass(frozen=True)
class ProjectViewer:
    project_id: str
    role: str                    # 'owner'|'editor'|'commenter'|'viewer'
    user: User | None            # None for anonymous guests
    token_id: str | None = None  # agent token
    share_link_id: str | None = None
    guest_name: str | None = None

    @property
    def user_id(self) -> str | None:
        return str(self.user.id) if self.user is not None else None

    @property
    def external(self) -> bool:
        """A token, a share-link visitor (signed in or not) or anonymous (``access.common.is_external``)."""
        return is_external(self.token_id, self.share_link_id, self.user_id)

    @property
    def hides_confidential(self) -> bool:
        """Share-link visitors, signed in or not: confidential papers and sources do not exist for them."""
        return is_guest(self.token_id, self.share_link_id, self.user_id)

    @property
    def origin(self) -> str:
        """``guest`` for every share-link visitor; a signed-in one keeps its account as author."""
        return origin_of(self.token_id, self.share_link_id, self.user_id)

    @property
    def display_name(self) -> str:
        if self.user is not None:
            return self.user.display_name
        return self.guest_name or "Guest"

    def actor(self):
        """``ydocs.Actor`` for edits made by this viewer."""
        return textdocs.make_actor(self.origin, user_id=self.user.id if self.user else None,
                                   token_id=self.token_id, share_link_id=self.share_link_id)

    def can(self, min_role: str) -> bool:
        return role_rank(self.role) >= role_rank(min_role)

    @property
    def identity(self) -> str:
        """Who holds a live connection, for per-viewer caps: the token, else the user, else the link."""
        if self.token_id:
            return f"token:{self.token_id}"
        if self.user is not None:
            return f"user:{self.user.id}"
        return f"link:{self.share_link_id}"


@dataclass(frozen=True)
class Credentials:
    session: str = ""
    bearer: str = ""
    share: str = ""
    guest_name: str | None = None


class AccessDenied(Exception):
    def __init__(self, status: int, detail: str, code: str) -> None:
        super().__init__(detail)
        self.status, self.detail, self.code = status, detail, code

    def http(self) -> HTTPException:
        headers = {"WWW-Authenticate": "Bearer"} if self.code == "invalid_token" else None
        return HTTPException(self.status, detail={"detail": self.detail, "code": self.code}, headers=headers)


def _not_found() -> AccessDenied:
    return AccessDenied(404, "no such project", "not_found")


def clean_guest_name(raw: str | None) -> str | None:
    name = unquote(raw or "").strip()
    name = "".join(c for c in name if c.isprintable())[:MAX_GUEST_NAME].strip()
    return name or None


def _via_token(conn, project_id: str, bearer: str) -> tuple[ProjectViewer, Principal]:
    principal = tokens.principal_for_token(bearer)
    if principal is None:
        raise AccessDenied(401, "missing or invalid agent token", "invalid_token")
    if principal.project_id != project_id:
        raise _not_found()
    if not (principal.has("projects:read") or principal.has("projects:write")):
        raise AccessDenied(403, "token lacks scope 'projects:read'", "insufficient_scope")
    role = member_role(conn, project_id, principal.user.id)
    if role is None:
        raise _not_found()
    if not principal.has("projects:write"):
        role = "viewer"
    return ProjectViewer(project_id, role, principal.user, token_id=principal.token_id), principal


def _via_share(conn, project_id: str, creds: Credentials, user: User | None) -> ProjectViewer:
    link = resolve_share_token(conn, creds.share)
    if link is None:
        raise AccessDenied(401, "this share link is invalid, expired or revoked", "invalid_share")
    if str(link["project_id"]) != project_id:
        raise _not_found()
    guest_name = None if user else creds.guest_name
    if guest_name and _a_members_name(conn, project_id, guest_name):
        raise AccessDenied(409, "a member of this project has that name; choose another", "guest_name_taken")
    return ProjectViewer(project_id, link["role"], user, share_link_id=str(link["id"]), guest_name=guest_name)


def _a_members_name(conn, project_id: str, name: str) -> bool:
    """A guest may not appear under a member's display name or username (ADR 3 §9), in any case."""
    return conn.execute(
        "SELECT 1 FROM project_members m JOIN users u ON u.id = m.user_id WHERE m.project_id = %s "
        "AND (lower(u.display_name) = lower(%s) OR lower(u.username) = lower(%s))",
        (project_id, name.strip(), name.strip())).fetchone() is not None


def resolve(conn, project_id: str, creds: Credentials) -> tuple[ProjectViewer, Principal | None]:
    """The viewer for these credentials or ``AccessDenied`` (no role check yet)."""
    if not project_exists(conn, project_id):
        raise _not_found() if (creds.bearer or creds.session or creds.share) else _unauthenticated()
    if creds.bearer:
        return _via_token(conn, project_id, creds.bearer)
    user = sessions.user_for_session(creds.session) if creds.session else None
    if user is not None:
        role = member_role(conn, project_id, user.id)
        if role is not None:
            return ProjectViewer(project_id, role, user), None
    if creds.share:
        return _via_share(conn, project_id, creds, user), None
    raise _not_found() if user is not None else _unauthenticated()


def _unauthenticated() -> AccessDenied:
    return AccessDenied(401, "not signed in", "unauthorized")


def check_role(viewer: ProjectViewer, principal: Principal | None, min_role: str) -> None:
    if viewer.can(min_role):
        return
    if principal is not None and not principal.has("projects:write"):
        raise AccessDenied(403, "token lacks scope 'projects:write'", "insufficient_scope")
    raise AccessDenied(403, f"this needs the {min_role} role", "forbidden")


def audit(conn, viewer: ProjectViewer, action: str, status: str = "ok") -> None:
    """One ``audit_log`` row for share-link and agent-token access; members are not logged.

    The upload allowance counts these rows (``access.project_tools.limits``), so the request fails
    (500 ``audit_failed``) when its row cannot be written (ADR 3 §8); the values are sanitised first."""
    if not viewer.external:
        return
    detail = {"role": viewer.role, "share_link_id": viewer.share_link_id, "guest_name": viewer.guest_name}
    try:
        with conn.transaction():
            conn.execute(
                "INSERT INTO audit_log (user_id, token_id, tool, project_id, status, detail)"
                " VALUES (%s, %s, %s, %s, %s, %s::jsonb)",
                (viewer.user.id if viewer.user else None, viewer.token_id,
                 audit_log.clean_text(f"project:{action}", 200), viewer.project_id,
                 audit_log.clean_text(status, 100), json.dumps(audit_log.clean_detail(detail))),
            )
    except Exception as exc:
        log.exception("audit_log insert failed for project %s; the request fails", viewer.project_id)
        raise AccessDenied(500, "the request could not be logged, so nothing was done",
                           "audit_failed") from exc


def _publish_context(viewer: ProjectViewer, principal: Principal | None) -> None:
    if viewer.user is not None:
        current_user_var.set(viewer.user)
    if principal is not None:
        current_principal_var.set(principal)


def authorize(project_id: str, creds: Credentials, min_role: str, action: str, *,
              tokens_ok: bool = True, guests_ok: bool = True) -> ProjectViewer:
    """Resolve, check kind and role, audit. Raises ``AccessDenied``."""
    if min_role not in ROLES:
        raise ValueError(f"unknown role {min_role!r}")
    with db.connection() as conn:
        viewer, principal = resolve(conn, project_id, creds)
        if viewer.token_id and not tokens_ok:
            raise AccessDenied(403, "agent tokens cannot do this", "forbidden")
        if viewer.hides_confidential and not guests_ok:  # every share-link visitor, signed in or not
            raise AccessDenied(403, "share links cannot do this", "forbidden")
        check_role(viewer, principal, min_role)
        audit(conn, viewer, action)
    _publish_context(viewer, principal)
    return viewer


def credentials_from_request(request: Request) -> Credentials:
    share = request.headers.get("x-share-token") or request.query_params.get("share") or ""
    return Credentials(session=request.cookies.get(settings.session_cookie, ""),
                       bearer=bearer_token(request), share=share.strip(),
                       guest_name=clean_guest_name(request.headers.get("x-guest-name")))


def project_viewer(min_role: str, *, tokens_ok: bool = True,
                   guests_ok: bool = True) -> Callable[..., ProjectViewer]:
    """FastAPI gate for routes with a ``project_id`` path parameter; returns the ``ProjectViewer``.

    ``tokens_ok``/``guests_ok=False`` keep agent tokens / share links off owner-type operations
    (members, share links, deleting the project).
    """
    if min_role not in ROLES:
        raise ValueError(f"unknown role {min_role!r}")

    def dependency(request: Request, project_id: UUID) -> ProjectViewer:
        route = request.scope.get("route")
        action = f"{request.method} {getattr(route, 'path', request.url.path)}"
        try:
            viewer = authorize(str(project_id), credentials_from_request(request), min_role, action,
                               tokens_ok=tokens_ok, guests_ok=guests_ok)
        except AccessDenied as exc:
            raise exc.http() from None
        request.state.project_viewer = viewer
        return viewer

    dependency.__auth_gate__ = True  # type: ignore[attr-defined]
    dependency.__tokens_ok__ = tokens_ok  # type: ignore[attr-defined] - read by the agent-parity guard
    dependency.__name__ = f"project_viewer_{min_role}"
    return dependency


def credentials_from_ws(websocket) -> Credentials:
    headers, query = websocket.headers, websocket.query_params
    share = headers.get("x-share-token") or query.get("share") or ""
    auth = headers.get("authorization", "")
    scheme, _, value = auth.partition(" ")
    return Credentials(session=websocket.cookies.get(settings.session_cookie, ""),
                       bearer=value.strip() if scheme.lower() == "bearer" else "", share=share.strip(),
                       guest_name=clean_guest_name(headers.get("x-guest-name") or query.get("guest")))


def viewer_for_ws(websocket, project_id: str, min_role: str = "viewer") -> ProjectViewer:
    """Same rules for websockets (synchronous DB access; call via a threadpool from async code).

    Credentials: session cookie, ``?share=``/``X-Share-Token``, ``?guest=``/``X-Guest-Name``,
    Bearer header. Raises ``AccessDenied`` (``.status`` 401/403/404) — close the socket then.
    """
    return authorize(str(project_id), credentials_from_ws(websocket), min_role,
                     "WS /api/projects/{project_id}/ws")


def recheck(project_id: str, creds: Credentials, min_role: str = "viewer") -> ProjectViewer | None:
    """Re-resolve the viewer of a live connection (SSE, websocket); None once access is gone.

    Synchronous. Not audited (the connection was audited when it opened); a revoked or expired
    share link, removed membership, revoked token or ended session all give None.
    """
    try:
        with db.connection() as conn:
            viewer, principal = resolve(conn, str(project_id), creds)
            check_role(viewer, principal, min_role)
    except AccessDenied:
        return None
    return viewer
