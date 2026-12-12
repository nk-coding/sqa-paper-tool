"""Re-exports of the auth gates for route modules: ``from sqa_papers.api.deps import current_user``."""

from ..auth.deps import agent_principal, current_user, public, require_admin, require_scope
from ..auth.models import Principal, User

__all__ = ["Principal", "User", "agent_principal", "current_user", "public", "require_admin", "require_scope"]
