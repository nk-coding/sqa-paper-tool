"""Guard (REORG §1): tokens are created inside a project. Legacy user-wide tokens (no project) are
rejected everywhere (REST agent API, MCP, project routes, git), a token stops working when its user
leaves the project, tokens are managed per project by members (editors create) and only listed
read-only across projects."""
# ruff: noqa: F811

import asyncio

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from reorg_agents_support import member, project_of, token_for

from sqa_papers import db
from sqa_papers.auth import tokens
from sqa_papers.gitrepo import access as git_access


def _legacy_token(user: dict) -> str:
    prefix, secret, full = tokens.new_token()
    with db.connection() as conn:
        conn.execute("INSERT INTO api_tokens (user_id, name, prefix, secret_hash, scopes) VALUES "
                     "(%s, 'legacy', %s, %s, %s)",
                     (user["id"], prefix, tokens.hash_secret(secret), list(tokens.SCOPES)))
    return full


def test_a_token_without_project_is_rejected_everywhere(app):
    client, user = signed_in(app)
    pid = project_of(client)
    legacy = _legacy_token(user)
    assert tokens.principal_for_token(legacy) is None
    agent = TestClient(app, headers={"Authorization": f"Bearer {legacy}"})
    assert agent.get("/api/v1/agent/ping").status_code == 401
    assert agent.post("/api/v1/agent/tools/find_paper", json={"query": "x"}).status_code == 401
    assert agent.get(f"/api/projects/{pid}/files").status_code == 401

    from sqa_papers.mcp_server import PaperTokenVerifier

    assert asyncio.run(PaperTokenVerifier(base_url="http://x/mcp").verify_token(legacy)) is None
    slug = client.get(f"/api/projects/{pid}").json()["slug"]
    assert git_access.by_agent_token(slug, user["username"], legacy) is None


def test_a_token_dies_with_its_users_membership(app):
    owner, _owner_row = signed_in(app)
    helper_client, helper = signed_in(app)
    pid = project_of(owner)
    member(owner, pid, helper, "editor")
    agent, created = token_for(app, helper_client, pid)
    ping = agent.get("/api/v1/agent/ping")
    assert ping.status_code == 200 and ping.json()["project_id"] == pid
    assert owner.delete(f"/api/projects/{pid}/members/{helper['id']}").status_code < 300
    assert agent.get("/api/v1/agent/ping").status_code == 401


def test_tokens_are_managed_inside_the_project(app):
    owner, _ = signed_in(app)
    viewer_client, viewer = signed_in(app)
    stranger, _ = signed_in(app)
    pid = project_of(owner, "Tokens")
    member(owner, pid, viewer, "viewer")
    body = {"name": "ci", "scopes": ["read"]}
    assert viewer_client.post(f"/api/projects/{pid}/tokens", json=body).status_code == 403
    assert stranger.post(f"/api/projects/{pid}/tokens", json=body).status_code == 404
    assert owner.post("/api/tokens", json=body).status_code == 405  # no user-wide tokens any more
    agent, created = token_for(app, owner, pid)
    assert agent.post(f"/api/projects/{pid}/tokens", json=body).status_code == 403  # tokens mint none
    tid = created["token"]["id"]
    assert created["token"]["project_id"] == pid
    assert [t["id"] for t in owner.get(f"/api/projects/{pid}/tokens").json()] == [tid]
    overview = owner.get("/api/tokens").json()
    assert [(t["id"], t["project_title"]) for t in overview] == [(tid, "Tokens")]
    assert stranger.delete(f"/api/projects/{pid}/tokens/{tid}").status_code == 404
    assert owner.delete(f"/api/projects/{pid}/tokens/{tid}").status_code == 200
    assert agent.get("/api/v1/agent/ping").status_code == 401
