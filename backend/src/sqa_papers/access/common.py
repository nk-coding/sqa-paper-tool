"""Shared types of the access layer: who is asking, errors, addresses and deep links."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from ..config import settings

# Answer to a call that gave up waiting for a database lock (code ``busy``, HTTP 503; api/app.py).
BUSY_DETAIL = "Another operation is still working on this data. Nothing was changed; try again shortly."


def is_external(token_id: Any, share_link_id: Any, user_id: Any) -> bool:
    """The one definition of "external" (ADR 3 §1, docs/develop/auth.md): an agent token, anyone who
    came through a share link (signed in or not: a session never turns a link into membership), or
    nobody signed in. Only signed-in project members (and the project chat acting for one) are
    internal. ``Viewer.external``, ``ProjectViewer.external`` and ``Who.is_external`` all use it."""
    return bool(token_id) or bool(share_link_id) or not user_id


def is_guest(token_id: Any, share_link_id: Any, user_id: Any) -> bool:
    """External but not an agent token: a share-link visitor or an anonymous caller. Confidential papers
    and sources do not exist for guests; they never act as a person (verify, sign off) nor manage."""
    return is_external(token_id, share_link_id, user_id) and not token_id


def origin_of(token_id: Any, share_link_id: Any, user_id: Any) -> str:
    """``ydoc_updates.origin`` / ``created_via`` of a caller: ``token``, ``guest`` for every share-link
    visitor (a signed-in one keeps its ``user_id`` as author) and ``user`` for members. Recorded only;
    no access decision reads it except ``review.require_person`` refusing the chat agent."""
    if token_id:
        return "token"
    return "guest" if is_guest(token_id, share_link_id, user_id) else "user"


@dataclass(frozen=True)
class Viewer:
    """Who is asking, and through which project (``access.visibility``).

    External (:func:`is_external`: a token, a share link or nobody signed in): caps, budget, audit;
    guests the papers of ``project_id`` (metadata only, ADR 10). Internal (session) viewers see the
    papers of their projects; with ``project_id`` only that project's."""

    user_id: str | None
    token_id: str | None = None
    scopes: frozenset[str] = field(default_factory=frozenset)
    role: str = "member"
    project_id: str | None = None
    share_link_id: str | None = None

    @property
    def external(self) -> bool:
        return is_external(self.token_id, self.share_link_id, self.user_id)

    def in_project(self, project_id: str | None) -> Viewer:
        return replace(self, project_id=str(project_id) if project_id else None)

    @classmethod
    def of(cls, who: Any, project_id: str | None = None) -> Viewer:
        """From an ``auth`` ``Principal`` (token; its ``project_id`` once tokens are project-bound),
        a ``ProjectViewer`` (member, token or guest of one project) or a ``User`` (session)."""
        if isinstance(who, Viewer):
            return who.in_project(project_id) if project_id else who
        project_id = project_id or getattr(who, "project_id", None)
        pid = str(project_id) if project_id else None
        user = getattr(who, "user", None)
        if hasattr(who, "share_link_id") or (user is not None and hasattr(who, "token_id")):
            token_id = getattr(who, "token_id", None)
            link = getattr(who, "share_link_id", None)
            return cls(
                user_id=str(user.id) if user is not None else None,
                token_id=str(token_id) if token_id else None,
                scopes=frozenset(getattr(who, "scopes", None) or ()),
                role=getattr(user, "role", "member") if user is not None else "member",
                project_id=pid,
                share_link_id=str(link) if link else None,
            )
        return cls(user_id=str(who.id), role=getattr(who, "role", "member"), project_id=pid)


class AccessError(Exception):
    """An expected refusal; ``status`` maps to HTTP, ``code`` is stable for clients."""

    def __init__(self, detail: str, code: str = "not_found", status: int = 404):
        super().__init__(detail)
        self.detail, self.code, self.status = detail, code, status


def not_found(what: str) -> AccessError:
    return AccessError(f"{what} not found", "not_found", 404)


def address(paper_ref: str, key: str) -> str:
    """Public item address, e.g. ``arxiv:2401.01234#fig:3``."""
    return f"{paper_ref}#{key}"


def deep_link(paper_id: Any, key: str | None = None, project_id: Any = None) -> str:
    """Reader link; with ``project_id`` the project's related-work reader (``/p/<project>/related/<id>``)."""
    if project_id:
        base = f"{settings.public_base_url}/p/{project_id}/related/{paper_id}"
    else:
        base = f"{settings.public_base_url}/p/{paper_id}"
    return f"{base}?item={key}" if key else base


def jsonable(value: Any) -> Any:
    """Rows → JSON-safe values (uuid, datetime → str)."""
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)
