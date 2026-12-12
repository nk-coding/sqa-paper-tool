"""Re-exports of the auth gates for route modules: ``from sqa_papers.api.deps import current_user``,
plus ``agent_or_user`` for the one route both agents and people open (the static agent guide)."""

from fastapi import Request

from ..auth.deps import agent_principal, bearer_token, current_user, public, require_admin, require_scope
from ..auth.models import Principal, User


def agent_or_user(request: Request) -> Principal | User:
    """An agent token with any scope, or else a signed-in user; anonymous callers get 401.

    A request that sends a Bearer token is judged by the token alone (an invalid one is refused, no
    fallback to a cookie)."""
    if bearer_token(request):
        return agent_principal(request)
    return current_user(request)


agent_or_user.__auth_gate__ = True  # type: ignore[attr-defined]

__all__ = ["Principal", "User", "agent_or_user", "agent_principal", "current_user", "public", "require_admin",
           "require_scope"]
