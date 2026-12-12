"""Guard: the callback only completes the sign-in this browser started, with an ID token the
configured issuer signed for this client and this sign-in's nonce."""
# ruff: noqa: F811

import uuid

from cryptography.hazmat.primitives.asymmetric import rsa
from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from oidc_fake_provider import claims_for, fake_keycloak, sign_in


def _start(app, provider, sub):
    client = TestClient(app, follow_redirects=False)
    start = client.get("/api/auth/oidc/login")
    return client, provider.authorize(start.headers["location"], claims_for(sub))


def _signed_in(client) -> bool:
    return client.get("/api/auth/me").status_code == 200


def test_a_wrong_state_is_refused(app):
    with fake_keycloak() as provider:
        client, callback = _start(app, provider, uuid.uuid4().hex)
        resp = client.get("/api/auth/oidc/callback", params={**callback, "state": "forged"})
        assert resp.headers["location"] == "/login?error=oidc_state" and not _signed_in(client)


def test_a_callback_without_the_state_cookie_is_refused(app):
    with fake_keycloak() as provider:
        _, callback = _start(app, provider, uuid.uuid4().hex)
        stranger = TestClient(app, follow_redirects=False)  # login CSRF: someone else's code
        resp = stranger.get("/api/auth/oidc/callback", params=callback)
        assert resp.headers["location"] == "/login?error=oidc_state" and not _signed_in(stranger)


def test_a_tampered_state_cookie_is_refused(app):
    with fake_keycloak() as provider:
        client, callback = _start(app, provider, uuid.uuid4().hex)
        cookie = client.cookies.get("sqa_oidc")
        client.cookies.clear()
        client.cookies.set("sqa_oidc", cookie[:-2] + ("AA" if cookie[-2:] != "AA" else "BB"),
                           path="/api/auth/oidc")
        resp = client.get("/api/auth/oidc/callback", params=callback)
        assert resp.headers["location"] == "/login?error=oidc_state"


def _token_case(app, **overrides) -> str:
    with fake_keycloak() as provider:
        provider.token_overrides = overrides
        client, resp = sign_in(app, provider, claims_for(uuid.uuid4().hex))
        assert not _signed_in(client)
        return resp.headers["location"]


def test_a_wrong_nonce_is_refused(app):
    assert _token_case(app, nonce="replayed") == "/login?error=oidc_token"


def test_a_token_for_another_audience_is_refused(app):
    assert _token_case(app, aud="other-client", azp="other-client") == "/login?error=oidc_token"


def test_a_token_whose_azp_names_another_client_is_refused(app):
    assert _token_case(app, aud=["sqa-paper-tool", "other"], azp="other") == "/login?error=oidc_token"


def test_a_token_from_another_issuer_is_refused(app):
    assert _token_case(app, iss="https://evil.example/realms/sqa") == "/login?error=oidc_token"


def test_an_expired_token_is_refused(app):
    assert _token_case(app, exp=1_000_000_000) == "/login?error=oidc_token"


def test_a_token_signed_with_an_unknown_key_is_refused(app):
    with fake_keycloak() as provider:
        client, callback = _start(app, provider, uuid.uuid4().hex)
        provider.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)  # not in JWKS
        published = provider.jwks()
        provider.jwks = lambda: {"keys": [{**published["keys"][0], "kid": "old"}]}
        resp = client.get("/api/auth/oidc/callback", params=callback)
        assert resp.headers["location"] == "/login?error=oidc_token" and not _signed_in(client)


def test_a_code_is_only_good_once(app):
    with fake_keycloak() as provider:
        client, callback = _start(app, provider, uuid.uuid4().hex)
        cookie = client.cookies.get("sqa_oidc")
        assert client.get("/api/auth/oidc/callback", params=callback).headers["location"] == "/"
        replay = TestClient(app, follow_redirects=False)
        replay.cookies.set("sqa_oidc", cookie, path="/api/auth/oidc")
        resp = replay.get("/api/auth/oidc/callback", params=callback)
        assert resp.headers["location"] == "/login?error=oidc_exchange" and not _signed_in(replay)


def test_a_provider_error_lands_on_the_login_page(app):
    with fake_keycloak():
        client = TestClient(app, follow_redirects=False)
        resp = client.get("/api/auth/oidc/callback", params={"error": "access_denied", "state": "x"})
        assert resp.headers["location"] == "/login?error=oidc_denied"
