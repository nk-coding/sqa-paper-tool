"""Who is calling: a signed-in ``User`` (session) or an agent ``Principal`` (bearer token)."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field

SCOPES = ("read", "register", "verify", "projects:read", "projects:write", "git")
# Shorthand a client may send instead of the list: every scope in ``SCOPES`` (stored expanded, so a
# scope added later never widens an existing token).
ALL_SCOPES = "all"
# A scope a token holds implicitly: editing a project includes reading it (the project's REST routes
# already let a ``projects:write`` token read; the tools follow the same rule).
IMPLIED_BY = {"projects:read": ("projects:write",)}


def holds(scopes, scope: str) -> bool:
    """Whether ``scopes`` grant ``scope``, directly or through a scope that implies it."""
    return scope in scopes or any(s in scopes for s in IMPLIED_BY.get(scope, ()))
ROLES = ("admin", "member")


@dataclass(frozen=True)
class User:
    id: str
    username: str
    display_name: str
    role: str
    auth_source: str = "local"  # local (password) | oidc (Keycloak, created on first sign-in)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    def public(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role,
            "auth_source": self.auth_source,
        }


@dataclass(frozen=True)
class Principal:
    """An external agent acting for ``user`` through token ``token_id``, inside project ``project_id``.

    Every token belongs to one project and sees only that project (papers, files, claims)."""

    user: User
    token_id: str
    scopes: tuple[str, ...] = field(default_factory=tuple)
    project_id: str | None = None

    def has(self, scope: str) -> bool:
        return holds(self.scopes, scope)


# The caller of the current request, for audit columns (created_by, uploaded_by, ...).
current_user_var: ContextVar[User | None] = ContextVar("current_user", default=None)
current_principal_var: ContextVar[Principal | None] = ContextVar("current_principal", default=None)


def user_from_row(row: dict) -> User:
    return User(
        id=str(row["id"]),
        username=row["username"],
        display_name=row.get("display_name") or row["username"],
        role=row["role"],
        auth_source=row.get("auth_source") or "local",
    )
