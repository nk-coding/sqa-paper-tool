"""``projects:write`` includes ``projects:read``: an edit-only token can call the project read tools."""

from sqa_papers.access.tools import TOOLS, scope_allows
from sqa_papers.auth.models import Principal, User


def _principal(scopes):
    user = User(id="u", username="u", display_name="u", role="member")
    return Principal(user=user, token_id="t", scopes=tuple(scopes))


def test_write_grants_the_project_read_tools():
    read_tools = [t for t in TOOLS.values() if t.scope == "projects:read"]
    assert read_tools
    assert all(scope_allows(("projects:write",), t.scope) for t in read_tools)
    assert _principal(["projects:write"]).has("projects:read")


def test_read_does_not_grant_write_and_nothing_else_is_implied():
    assert not scope_allows(("projects:read",), "projects:write")
    assert not _principal(["projects:read"]).has("projects:write")
    assert not _principal(["projects:write"]).has("read")
    assert not _principal(["projects:write"]).has("git")
