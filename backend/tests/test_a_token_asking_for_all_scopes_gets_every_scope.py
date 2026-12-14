"""Guards: ``scopes: ["all"]`` is a shorthand for every scope, stored expanded (so a scope added later
never widens an old token); unknown scopes are still refused."""
# ruff: noqa: F811

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401

from sqa_papers.auth.models import SCOPES
from sqa_papers.auth.tokens import normalise_scopes


def test_all_expands_to_every_scope_in_order():
    assert normalise_scopes(["all"]) == list(SCOPES)
    assert normalise_scopes(["git", "all"]) == list(SCOPES)
    assert normalise_scopes(["projects:write", "read"]) == ["read", "projects:write"]
    assert normalise_scopes(None) == ["read"]
    with pytest.raises(ValueError):
        normalise_scopes(["everything"])


def test_a_token_created_with_all_holds_every_scope_and_may_call_every_tool(app):
    owner, _ = signed_in(app)
    agent, created = agent_client(app, owner, scopes=("all",))
    assert created["token"]["scopes"] == list(SCOPES)
    tools = agent.get("/api/v1/agent/tools")
    assert tools.status_code == 200
    assert all(t["allowed"] for t in tools.json()["tools"])
    listed = owner.get(f"/api/projects/{created['project_id']}/tokens").json()
    assert listed[0]["scopes"] == list(SCOPES)
