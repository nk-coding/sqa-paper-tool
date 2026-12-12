"""A tiny Keycloak stand-in for the OIDC guard tests: discovery, JWKS, token and userinfo endpoints
served through ``httpx.MockTransport`` with a freshly generated RSA key.

``provider.authorize(location, claims)`` plays the browser at Keycloak: it reads the authorization
request the app redirected to and returns the callback query (code + state) the provider would
send back. The token endpoint checks the client secret, the redirect URI and the PKCE verifier.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from contextlib import contextmanager
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from db_fixtures import override
from fastapi.testclient import TestClient

from sqa_papers.auth import oidc

ISSUER = "https://keycloak.test/realms/sqa"
CLIENT_ID = "sqa-paper-tool"
CLIENT_SECRET = "test-client-secret"
REDIRECT_URI = "http://testserver/api/auth/oidc/callback"
BASE = f"{ISSUER}/protocol/openid-connect"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


class FakeProvider:
    def __init__(self) -> None:
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = secrets.token_hex(4)
        self.codes: dict[str, dict] = {}
        self.userinfo: dict | None = None
        self.token_overrides: dict = {}

    def metadata(self) -> dict:
        return {"issuer": ISSUER, "authorization_endpoint": f"{BASE}/auth", "token_endpoint": f"{BASE}/token",
                "jwks_uri": f"{BASE}/certs", "userinfo_endpoint": f"{BASE}/userinfo",
                "end_session_endpoint": f"{BASE}/logout"}

    def jwks(self) -> dict:
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        return {"keys": [{**jwk, "kid": self.kid, "use": "sig", "alg": "RS256"}]}

    def id_token(self, claims: dict, nonce: str) -> str:
        now = int(time.time())
        payload = {"iss": ISSUER, "aud": CLIENT_ID, "azp": CLIENT_ID, "iat": now, "exp": now + 300,
                   "nonce": nonce, **claims, **self.token_overrides}
        return jwt.encode(payload, self.key, algorithm="RS256", headers={"kid": self.kid})

    def authorize(self, location: str, claims: dict) -> dict:
        query = {k: v[0] for k, v in parse_qs(urlparse(location).query).items()}
        assert location.startswith(f"{BASE}/auth?")
        assert query["client_id"] == CLIENT_ID and query["code_challenge_method"] == "S256"
        assert "openid" in query["scope"].split()
        code = secrets.token_urlsafe(16)
        self.codes[code] = {"claims": claims, **query}
        return {"code": code, "state": query["state"]}

    def _token(self, request: httpx.Request) -> httpx.Response:
        expected = "Basic " + base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        grant = self.codes.pop(form.get("code", ""), None)
        if request.headers.get("authorization") != expected or grant is None:
            return httpx.Response(400, json={"error": "invalid_grant"})
        challenge = _b64(hashlib.sha256(form.get("code_verifier", "").encode()).digest())
        if challenge != grant["code_challenge"] or form.get("redirect_uri") != grant["redirect_uri"]:
            return httpx.Response(400, json={"error": "invalid_grant"})
        id_token = self.id_token(grant["claims"], grant["nonce"])
        return httpx.Response(200, json={"access_token": "at-" + grant["claims"]["sub"],
                                         "token_type": "Bearer", "id_token": id_token})

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url).split("?")[0]
        if url == f"{ISSUER}/.well-known/openid-configuration":
            return httpx.Response(200, json=self.metadata())
        if url == f"{BASE}/certs":
            return httpx.Response(200, json=self.jwks())
        if url == f"{BASE}/token" and request.method == "POST":
            return self._token(request)
        if url == f"{BASE}/userinfo" and self.userinfo is not None:
            return httpx.Response(200, json=self.userinfo)
        return httpx.Response(404)


@contextmanager
def fake_keycloak(**settings_overrides):
    """Point the app at a fresh FakeProvider (AUTH_MODE=oidc unless overridden)."""
    provider = FakeProvider()
    values = {"auth_mode": "oidc", "oidc_issuer": ISSUER, "oidc_client_id": CLIENT_ID,
              "oidc_client_secret": CLIENT_SECRET, "oidc_redirect_uri": REDIRECT_URI,
              "oidc_scopes": "openid profile email", "oidc_groups_claim": "groups",
              "oidc_admin_group": "paper-admins", "oidc_userinfo": False, "oidc_logout": False,
              "emergency_local_admin": False, **settings_overrides}
    old_transport = oidc.TRANSPORT
    oidc.TRANSPORT = httpx.MockTransport(provider.handle)
    oidc.CACHE.clear()
    try:
        with override(**values):
            yield provider
    finally:
        oidc.TRANSPORT = old_transport
        oidc.CACHE.clear()


def sign_in(app, provider: FakeProvider, claims: dict, next_path: str = "/") -> tuple[TestClient, object]:
    """The full browser round trip; returns the client and the callback's response."""
    client = TestClient(app, follow_redirects=False)
    start = client.get("/api/auth/oidc/login", params={"next": next_path})
    assert start.status_code == 303, start.text
    callback = provider.authorize(start.headers["location"], claims)
    return client, client.get("/api/auth/oidc/callback", params=callback)


def claims_for(sub: str, **extra) -> dict:
    return {"sub": sub, "preferred_username": f"user-{sub[:6]}", "name": "Ada Lovelace",
            "email": f"{sub[:6]}@example.org", **extra}
