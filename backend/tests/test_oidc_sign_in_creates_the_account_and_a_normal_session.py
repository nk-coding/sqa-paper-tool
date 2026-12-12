"""Guard: a Keycloak sign-in (code + PKCE, confidential client) creates the account just in time,
starts the ordinary session and keeps the account in step with the provider on later sign-ins."""
# ruff: noqa: F811

import uuid

from db_fixtures import app, temp_db  # noqa: F401
from oidc_fake_provider import claims_for, fake_keycloak, sign_in

from sqa_papers.auth import users


def test_the_first_sign_in_creates_an_oidc_account_and_a_session(app):
    sub = uuid.uuid4().hex
    with fake_keycloak() as provider:
        client, resp = sign_in(app, provider, claims_for(sub), next_path="/p/123?tab=files")
        assert resp.status_code == 303 and resp.headers["location"] == "/p/123?tab=files"
        me = client.get("/api/auth/me").json()
    assert me["username"] == f"user-{sub[:6]}" and me["display_name"] == "Ada Lovelace"
    assert me["auth_source"] == "oidc" and me["role"] == "member"
    row = next(u for u in users.list_users() if u["id"] == me["id"])
    assert row["email"] == f"{sub[:6]}@example.org"


def test_a_later_sign_in_updates_the_same_account_by_subject(app):
    sub = uuid.uuid4().hex
    with fake_keycloak() as provider:
        first, _ = sign_in(app, provider, claims_for(sub))
        renamed = claims_for(sub, name="Ada King", preferred_username=f"ada-{sub[:6]}")
        second, _ = sign_in(app, provider, renamed)
        a, b = first.get("/api/auth/me").json(), second.get("/api/auth/me").json()
    assert a["id"] == b["id"]
    assert b["display_name"] == "Ada King" and b["username"] == f"ada-{sub[:6]}"


def test_a_taken_username_gets_a_suffix_and_never_links_the_local_account(app):
    name = f"taken{uuid.uuid4().hex[:6]}"
    local = users.create_user(name, "password123")
    with fake_keycloak() as provider:
        client, _ = sign_in(app, provider, claims_for(uuid.uuid4().hex, preferred_username=name.upper()))
        me = client.get("/api/auth/me").json()
    assert me["id"] != local["id"] and me["username"] == f"{name}-2"


def test_the_redirect_after_sign_in_stays_on_this_site(app):
    with fake_keycloak() as provider:
        for evil in ("//evil.example/x", "https://evil.example/", "/\\evil.example"):
            _, resp = sign_in(app, provider, claims_for(uuid.uuid4().hex), next_path=evil)
            assert resp.headers["location"] == "/", evil


def test_userinfo_claims_are_merged_when_configured(app):
    sub = uuid.uuid4().hex
    with fake_keycloak(oidc_userinfo=True) as provider:
        provider.userinfo = {"sub": sub, "name": "From Userinfo", "groups": ["paper-admins"]}
        client, _ = sign_in(app, provider, {"sub": sub, "preferred_username": f"ui-{sub[:6]}"})
        me = client.get("/api/auth/me").json()
        assert me["display_name"] == "From Userinfo" and me["role"] == "admin"
        provider.userinfo = {"sub": "someone-else"}
        _, resp = sign_in(app, provider, {"sub": sub})
        assert resp.headers["location"] == "/login?error=oidc_token"


def test_a_disabled_account_cannot_sign_in_via_oidc(app):
    sub = uuid.uuid4().hex
    with fake_keycloak() as provider:
        client, _ = sign_in(app, provider, claims_for(sub))
        users.update_user(client.get("/api/auth/me").json()["id"], {"disabled": True})
        again, resp = sign_in(app, provider, claims_for(sub))
        assert resp.headers["location"] == "/login?error=oidc_disabled"
        assert again.get("/api/auth/me").status_code == 401


def test_logout_ends_the_session_and_offers_the_provider_logout_when_enabled(app):
    with fake_keycloak(oidc_logout=True) as provider:
        client, _ = sign_in(app, provider, claims_for(uuid.uuid4().hex))
        out = client.post("/api/auth/logout").json()
    assert out["logout_url"].startswith("https://keycloak.test/realms/sqa/protocol/openid-connect/logout?")
    assert "client_id=sqa-paper-tool" in out["logout_url"]
    assert client.get("/api/auth/me").status_code == 401
