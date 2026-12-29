"""Guard (ADR 13, ``auth.git_tokens``): a personal git token opens nothing but ``/git/`` (no REST, no MCP,
no token management), people see and revoke only their own, and every one expires."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import asyncio

import psycopg
import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from git_stubs import personal_token
from reorg_agents_support import project_of, token_for

from sqa_papers import db
from sqa_papers.auth import git_tokens, tokens


def test_it_opens_no_api_and_is_no_agent_token(app):
    client, _ = signed_in(app)
    pid = project_of(client)
    made = client.post("/api/git/tokens", json={"name": "laptop"}).json()
    secret = made["secret"]
    assert secret.startswith("sqa_git_") and "secret_hash" not in made["token"]
    bearer = TestClient(app, headers={"Authorization": f"Bearer {secret}"})
    assert bearer.get("/api/v1/agent/ping").status_code == 401
    assert bearer.get(f"/api/projects/{pid}/files").status_code == 401
    assert bearer.get("/api/git/tokens").status_code == 401
    # Not even under the agent tokens' prefix: the lookup key is the same table's.
    assert tokens.principal_for_token(secret.replace("sqa_git_", "sqa_pat_")) is None

    from sqa_papers.mcp_server import PaperTokenVerifier

    assert asyncio.run(PaperTokenVerifier(base_url="http://x/mcp").verify_token(secret)) is None
    assert client.get("/api/tokens").json() == []
    agent, _created = token_for(app, client, pid, scopes=("git",))
    assert agent.post("/api/git/tokens", json={"name": "more"}).status_code == 401  # tokens mint none


def test_people_manage_only_their_own_and_every_one_expires(app):
    client, user = signed_in(app)
    other, _ = signed_in(app)
    made = client.post("/api/git/tokens", json={"name": "laptop"}).json()["token"]
    with db.connection() as conn:
        days = conn.execute("SELECT extract(day FROM expires_at - created_at + interval '1 minute') AS d"
                            " FROM api_tokens WHERE id = %s", (made["id"],)).fetchone()["d"]
    assert days == 180
    assert client.post("/api/git/tokens", json={"name": "x", "expires_days": 366}).status_code == 422
    assert client.post("/api/git/tokens", json={"name": "x", "expires_days": None}).status_code == 422
    with pytest.raises(psycopg.errors.CheckViolation), db.connection() as conn:
        conn.execute("UPDATE api_tokens SET expires_at = NULL WHERE id = %s", (made["id"],))
    assert other.get("/api/git/tokens").json() == []
    assert other.delete(f"/api/git/tokens/{made['id']}").status_code == 404
    assert [t["id"] for t in client.get("/api/git/tokens").json()] == [made["id"]]
    assert client.delete(f"/api/git/tokens/{made['id']}").status_code == 200
    assert client.get("/api/git/tokens").json() == []
    for _ in range(git_tokens.MAX_ACTIVE):
        personal_token(user)
    full = client.post("/api/git/tokens", json={"name": "one too many"})
    assert (full.status_code, full.json()["code"]) == (409, "token_limit")
