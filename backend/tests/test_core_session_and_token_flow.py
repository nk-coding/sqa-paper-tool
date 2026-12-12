"""End-to-end against Postgres: login sets a session, project tokens authenticate agents and can be
revoked."""

import uuid

from fastapi.testclient import TestClient

from sqa_papers.api.app import create_app
from sqa_papers.auth import tokens, users


def test_login_token_and_revocation(migrated_db):
    name = f"u{uuid.uuid4().hex[:8]}"
    users.create_user(name, "password123", role="admin")
    client = TestClient(create_app(with_mcp=False))

    assert client.get("/api/auth/me").status_code == 401
    login = "/api/auth/login"
    assert client.post(login, json={"username": name, "password": "nope"}).status_code == 401
    assert client.post(login, json={"username": name, "password": "password123"}).status_code == 200
    assert client.get("/api/auth/me").json()["username"] == name

    project = client.post("/api/projects", json={"title": "Agents", "template": "article"}).json()
    base = f"/api/projects/{project['id']}/tokens"
    created = client.post(base, json={"name": "pi", "scopes": ["read", "verify"]}).json()
    principal = tokens.principal_for_token(created["secret"])
    assert principal is not None and principal.has("verify") and not principal.has("register")
    assert principal.project_id == project["id"]

    assert client.delete(f"{base}/{created['token']['id']}").status_code == 200
    assert tokens.principal_for_token(created["secret"]) is None
    assert client.get(f"{base}/{created['token']['id']}/calls").status_code == 200
