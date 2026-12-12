"""Guard: an agent holding nothing but a project token and the app's address reaches the guide for
agents from the app itself — the MCP instructions sent at initialize point to it, the MCP tool and
resource return it, and ``GET /api/v1/agent/guide`` serves it to any token (whatever its scopes) or a
signed-in user, never to anonymous callers."""
# ruff: noqa: F811

import asyncio

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient

from sqa_papers import agent_guide

fastmcp = pytest.importorskip("fastmcp")
TITLE = agent_guide.source().splitlines()[0]


def _initialize():
    from sqa_papers.mcp_server import create_server

    async def run():
        async with fastmcp.Client(create_server(), mode="legacy") as client:
            listed = await client.list_resources()
            read = await client.read_resource(agent_guide.RESOURCE_URI)
            return client.initialize_result.instructions, listed, read

    return asyncio.run(run())


def test_the_mcp_instructions_point_to_the_guide_and_the_resource_serves_it():
    instructions, listed, read = _initialize()
    for hint in (agent_guide.TOOL_NAME, agent_guide.RESOURCE_URI, agent_guide.url()):
        assert hint in instructions, f"initialize instructions do not mention {hint}"
    assert agent_guide.RESOURCE_URI in {str(r.uri) for r in listed}
    assert read[0].text == agent_guide.text() and read[0].text.startswith(TITLE)


def test_the_guide_route_serves_any_token_and_signed_in_users(app):
    user_client, _ = signed_in(app)
    for scopes in (("git",), ("projects:read",), ("read", "register", "verify")):
        token_client, _ = agent_client(app, user_client, scopes=scopes)
        resp = token_client.get(agent_guide.REST_PATH)
        assert resp.status_code == 200, (scopes, resp.text)
        assert resp.headers["content-type"].startswith("text/plain")
        assert resp.text == agent_guide.text() and agent_guide.PLACEHOLDER not in resp.text
    assert user_client.get(agent_guide.REST_PATH).text.startswith(TITLE)


def test_the_guide_route_refuses_anonymous_and_invalid_callers(app):
    assert TestClient(app).get(agent_guide.REST_PATH).status_code == 401
    bogus = TestClient(app, headers={"Authorization": "Bearer sqa_pat_nope_nope"})
    assert bogus.get(agent_guide.REST_PATH).status_code == 401


def test_the_guide_tool_needs_no_particular_scope_and_the_listing_names_the_guide(app):
    user_client, _ = signed_in(app)
    token_client, _ = agent_client(app, user_client, scopes=("git",))
    listing = token_client.get("/api/v1/agent/tools").json()
    assert listing["guide"] == agent_guide.url()
    allowed = {t["name"]: t["allowed"] for t in listing["tools"]}
    assert allowed[agent_guide.TOOL_NAME] and not allowed["find_paper"]
    resp = token_client.post(f"/api/v1/agent/tools/{agent_guide.TOOL_NAME}", json={})
    assert resp.status_code == 200, resp.text
    assert resp.json()["guide"] == agent_guide.text()
    assert token_client.post("/api/v1/agent/tools/find_paper", json={"query": "x"}).status_code == 403
