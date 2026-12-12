"""Guard: with AUTH_MODE=oidc the password form is closed; EMERGENCY_LOCAL_ADMIN reopens it for local
admin accounts only. OIDC accounts never sign in with a password; agent tokens are unaffected."""
# ruff: noqa: F811

import uuid

from db_fixtures import agent_client, app, override, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from oidc_fake_provider import claims_for, fake_keycloak, sign_in

from sqa_papers.auth import users


def _local(role: str) -> str:
    name = f"l{uuid.uuid4().hex[:8]}"
    users.create_user(name, "password123", role=role)
    return name


def _login(app, name: str, password: str = "password123") -> int:
    return TestClient(app).post("/api/auth/login", json={"username": name, "password": password}).status_code


def test_oidc_mode_refuses_every_password_sign_in(app):
    admin = _local("admin")
    with fake_keycloak():
        assert _login(app, admin) == 403
        assert TestClient(app).get("/api/auth/config").json() == {"oidc": True, "local": False,
                                                                  "emergency": False}


def test_the_emergency_switch_admits_local_admins_only(app):
    admin, member = _local("admin"), _local("member")
    with fake_keycloak(emergency_local_admin=True):
        assert TestClient(app).get("/api/auth/config").json() == {"oidc": True, "local": True,
                                                                  "emergency": True}
        assert _login(app, admin) == 200
        assert _login(app, member) == 401
        assert _login(app, admin, "wrong-password") == 401


def test_an_oidc_account_never_signs_in_with_a_password(app):
    with fake_keycloak(auth_mode="both", oidc_admin_group="paper-admins") as provider:
        client, _ = sign_in(app, provider, claims_for(uuid.uuid4().hex, groups=["paper-admins"]))
        me = client.get("/api/auth/me").json()
        assert _login(app, me["username"]) == 401
        assert client.post("/api/auth/password", json={"old_password": "x",
                                                       "new_password": "password123"}).status_code == 400
        assert users.update_user(me["id"], {"display_name": "ok"})["display_name"] == "ok"


def test_local_mode_has_no_oidc_routes(app):
    with override(auth_mode="local"):
        client = TestClient(app, follow_redirects=False)
        assert client.get("/api/auth/oidc/login").status_code == 404
        assert client.get("/api/auth/config").json()["oidc"] is False


def test_agent_tokens_keep_working_in_oidc_mode(app):
    owner, _ = signed_in(app)  # signed in while local sign-in was on
    agent, _ = agent_client(app, owner, scopes=("read",))
    with fake_keycloak():
        assert agent.get("/api/v1/agent/ping").status_code == 200
