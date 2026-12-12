"""FastAPI dependencies that gate every route (closed by default; see tests/test_core_route_guard.py).

- ``current_user``: a browser session (cookie ``SESSION_COOKIE``).
- ``require_admin``: a session of an admin.
- ``agent_principal``: an external agent (``Authorization: Bearer sqa_pat_…``).
- ``require_scope(scope)``: an agent principal holding ``scope``.

Each dependency carries ``__auth_gate__ = True`` so the route-guard test can recognise it.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status

from ..config import settings
from . import sessions, tokens
from .models import Principal, User, current_principal_var, current_user_var


def _unauthorized(detail: str = "not signed in", code: str = "unauthorized") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"detail": detail, "code": code})


def current_user(request: Request) -> User:
    user = sessions.user_for_session(request.cookies.get(settings.session_cookie, ""))
    if user is None:
        raise _unauthorized()
    current_user_var.set(user)
    request.state.user = user
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail={"detail": "admin only", "code": "forbidden"})
    return user


def bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    return value.strip() if scheme.lower() == "bearer" else ""


def agent_principal(request: Request) -> Principal:
    principal = tokens.principal_for_token(bearer_token(request))
    if principal is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail={"detail": "missing or invalid agent token", "code": "invalid_token"},
            headers={"WWW-Authenticate": "Bearer"},
        )
    current_user_var.set(principal.user)
    current_principal_var.set(principal)
    request.state.principal = principal
    return principal


def require_scope(scope: str) -> Callable[..., Principal]:
    def dependency(principal: Principal = Depends(agent_principal)) -> Principal:
        if not principal.has(scope):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail={"detail": f"token lacks scope '{scope}'", "code": "insufficient_scope"},
            )
        return principal

    dependency.__auth_gate__ = True  # type: ignore[attr-defined]
    dependency.__name__ = f"require_scope_{scope}"
    return dependency


def public(request: Request) -> None:
    """Explicitly open route (health, login). The guard test accepts only listed paths."""
    return None


for _fn in (current_user, require_admin, agent_principal, public):
    _fn.__auth_gate__ = True  # type: ignore[attr-defined]
