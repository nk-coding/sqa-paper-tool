"""Guard: OIDC_ADMIN_GROUP is optional. Without it a new OIDC account is admin while the instance has
no admin who can sign in (so somebody can hand out roles in the app), every later one a member; a
local bootstrap admin counts only where the password form admits it (AUTH_MODE=both, or the
emergency switch), not in plain OIDC mode. Roles set in the app stay. ``sqa-papers set-role`` repairs
a wrong start from the server."""
# ruff: noqa: F811

import uuid

import psycopg
import pytest
from db_fixtures import app, override, temp_db, temp_db_name  # noqa: F401
from oidc_fake_provider import claims_for, fake_keycloak, sign_in
from psycopg.conninfo import make_conninfo

from sqa_papers import cli, db
from sqa_papers.auth import users


@pytest.fixture(scope="module")
def fresh_db(temp_db):
    """A database of its own: "the first OIDC account" needs one that has none yet."""
    from sqa_papers.config import settings

    name = temp_db_name()
    with psycopg.connect(temp_db, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    db.close_pool()
    try:
        with override(database_url=make_conninfo(settings.database_url, dbname=name)):
            db.run_migrations()
            yield
            db.close_pool()
    finally:
        with psycopg.connect(temp_db, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _me(app, provider, claims) -> dict:
    client, resp = sign_in(app, provider, claims)
    assert resp.headers["location"] == "/", resp.headers["location"]
    return client.get("/api/auth/me").json()


def test_the_first_oidc_account_is_admin_the_others_members_and_the_cli_repairs(app, fresh_db, capsys):
    users.create_user("bootstrap", "password123", role="admin")  # local: does not count
    first, second = uuid.uuid4().hex, uuid.uuid4().hex
    with fake_keycloak(oidc_admin_group="") as provider:
        assert _me(app, provider, claims_for(first, groups=[]))["role"] == "admin"
        me = _me(app, provider, claims_for(second, groups=["paper-admins"]))
        assert me["role"] == "member"
        # Roles are the app's: the next sign-ins keep them.
        assert _me(app, provider, claims_for(first))["role"] == "admin"
        assert cli.main(["set-role", me["username"], "admin"]) == 0
        assert "is now admin" in capsys.readouterr().out
        assert _me(app, provider, claims_for(second, groups=[]))["role"] == "admin"
    assert cli.main(["set-role", "nobody-here", "admin"]) == 1


def test_with_an_admin_group_the_first_account_gets_no_head_start(app, fresh_db):
    with fake_keycloak() as provider:  # oidc_admin_group="paper-admins"
        with db.connection() as conn:
            conn.execute("DELETE FROM users WHERE auth_source = 'oidc'")
        assert _me(app, provider, claims_for(uuid.uuid4().hex, groups=["staff"]))["role"] == "member"


def test_the_first_account_rule_applies_only_while_no_admin_can_sign_in(app, fresh_db):
    with db.connection() as conn:
        conn.execute("DELETE FROM users WHERE auth_source = 'oidc'")
    users.create_user(f"local-{uuid.uuid4().hex[:6]}", "password123", role="admin")
    # AUTH_MODE=both: the local admin signs in with a password, so nobody gets a head start.
    with fake_keycloak(oidc_admin_group="", auth_mode="both") as provider:
        assert _me(app, provider, claims_for(uuid.uuid4().hex, groups=[]))["role"] == "member"
    with fake_keycloak(oidc_admin_group="") as provider:  # plain OIDC: the local admin is locked out
        admin = _me(app, provider, claims_for(uuid.uuid4().hex, groups=[]))
        assert admin["role"] == "admin"
        assert _me(app, provider, claims_for(uuid.uuid4().hex, groups=[]))["role"] == "member"
        with db.connection() as conn:  # the only OIDC admin is disabled: the next account steps in
            conn.execute("UPDATE users SET disabled = true WHERE id = %s", (admin["id"],))
        assert _me(app, provider, claims_for(uuid.uuid4().hex, groups=[]))["role"] == "admin"
