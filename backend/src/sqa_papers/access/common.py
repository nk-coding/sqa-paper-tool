"""Shared types of the access layer: who is asking, errors, addresses and deep links."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

from ..config import settings


@dataclass(frozen=True)
class Viewer:
    """Who is asking, and through which project (``access.visibility``).

    ``token_id`` (agent) or ``share_link_id`` (guest) set = external: caps, budget, audit, only the
    non-confidential papers of ``project_id``. Internal (session) viewers see the papers of their
    projects; with ``project_id`` only that project's."""

    user_id: str | None
    token_id: str | None = None
    scopes: frozenset[str] = field(default_factory=frozenset)
    role: str = "member"
    project_id: str | None = None
    share_link_id: str | None = None

    @property
    def external(self) -> bool:
        return self.token_id is not None or self.share_link_id is not None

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
