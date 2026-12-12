"""Guard: admins are the members of OIDC_ADMIN_GROUP in the groups claim, re-synced on every
sign-in; leaving the group demotes, a missing claim leaves the role untouched (llm-proxy ADR-0003)."""
# ruff: noqa: F811

import uuid

from db_fixtures import app, temp_db  # noqa: F401
from oidc_fake_provider import claims_for, fake_keycloak, sign_in


def _role(app, provider, claims) -> str:
    client, resp = sign_in(app, provider, claims)
    assert resp.headers["location"] == "/", resp.headers["location"]
    return client.get("/api/auth/me").json()["role"]


def test_joining_and_leaving_the_admin_group_promotes_and_demotes(app):
    sub = uuid.uuid4().hex
    with fake_keycloak() as provider:
        assert _role(app, provider, claims_for(sub, groups=["staff"])) == "member"
        assert _role(app, provider, claims_for(sub, groups=["staff", "paper-admins"])) == "admin"
        assert _role(app, provider, claims_for(sub, groups=["staff"])) == "member"
        assert _role(app, provider, claims_for(sub, groups=[])) == "member"


def test_a_missing_groups_claim_keeps_the_current_role(app):
    sub = uuid.uuid4().hex
    with fake_keycloak() as provider:
        assert _role(app, provider, claims_for(sub, groups=["paper-admins"])) == "admin"
        assert _role(app, provider, claims_for(sub)) == "admin"
        assert _role(app, provider, claims_for(uuid.uuid4().hex)) == "member"  # new account: member


def test_full_group_paths_and_nested_claims_are_understood(app):
    with fake_keycloak() as provider:
        assert _role(app, provider, claims_for(uuid.uuid4().hex, groups=["/paper-admins"])) == "admin"
    with fake_keycloak(oidc_groups_claim="realm_access.roles") as provider:
        nested = claims_for(uuid.uuid4().hex, realm_access={"roles": ["paper-admins"]})
        assert _role(app, provider, nested) == "admin"


def test_without_an_admin_group_roles_are_left_to_the_app(app):
    # Not the instance's first OIDC account (test_oidc_without_an_admin_group_the_first_account_is_admin).
    with fake_keycloak() as provider:
        _role(app, provider, claims_for(uuid.uuid4().hex))
    sub = uuid.uuid4().hex
    with fake_keycloak(oidc_admin_group="") as provider:
        assert _role(app, provider, claims_for(sub, groups=["paper-admins"])) == "member"
