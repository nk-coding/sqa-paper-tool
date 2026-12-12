"""Sign-in with the institute Keycloak: OIDC Authorization Code flow with PKCE, confidential client.

1. ``begin(next)`` builds the authorization URL and a short-lived signed cookie holding the
   ``state``, ``nonce``, PKCE verifier and the page to return to.
2. ``finish(code, state, cookie)`` checks the state against the cookie, exchanges the code at
   the token endpoint (client secret + verifier), validates the ID token (signature from the
   issuer's JWKS, ``iss``, ``aud``/``azp``, ``exp``/``iat``, ``nonce``) and, with
   ``OIDC_USERINFO``, merges the userinfo claims (same ``sub``). The caller then provisions the
   user (``provisioning.sync_user``) and starts a normal session.

Discovery and JWKS are cached in memory (an unknown ``kid`` refetches the keys, at most every
``JWKS_MIN_REFRESH`` s). Every provider URL must be https unless HTTP is explicitly allowed
(``Settings.insecure_http_allowed``). Tests swap ``TRANSPORT`` for an ``httpx.MockTransport``.
Adapted from the thesis platform's ``gutachten.auth.oidc``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
import jwt

from ..config import settings

ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512"]
LEEWAY = 30
DISCOVERY_TTL = 3600
JWKS_TTL = 3600
JWKS_MIN_REFRESH = 30
HTTP_TIMEOUT = 10
STATE_TTL = 600
STATE_COOKIE = "sqa_oidc"


def state_cookie_path() -> str:
    """The sign-in state cookie goes only to the OIDC routes (under the app's path prefix)."""
    return f"{settings.base_path}/api/auth/oidc"


# None = real network; tests put an httpx.MockTransport here.
TRANSPORT: httpx.BaseTransport | None = None


class OidcError(Exception):
    """A sign-in that cannot complete. ``code`` goes to the login page as ``?error=oidc_<code>``."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _client() -> httpx.Client:
    return httpx.Client(timeout=HTTP_TIMEOUT, transport=TRANSPORT, follow_redirects=False)


def _check_url(url: object, what: str) -> str:
    if not isinstance(url, str) or not url.lower().startswith(("https://", "http://")):
        raise OidcError("provider", f"provider metadata has no usable {what}")
    if url.lower().startswith("http://") and not settings.insecure_http_allowed:
        raise OidcError("provider", f"provider {what} is not https")
    return url


def _get_json(url: str, **kwargs) -> dict:
    try:
        with _client() as client:
            resp = client.get(url, **kwargs)
        resp.raise_for_status()
        data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise OidcError("provider", f"provider request failed: {type(exc).__name__}") from exc
    if not isinstance(data, dict):
        raise OidcError("provider", "provider answered with something other than a JSON object")
    return data


class _Cache:
    """Discovery document and signing keys of the configured issuer."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.clear()

    def clear(self) -> None:
        self._meta: dict = {}
        self._meta_at = 0.0
        self._meta_issuer = ""
        self._keys: dict[str, jwt.PyJWK] = {}
        self._keys_at = 0.0

    def metadata(self) -> dict:
        with self._lock:
            fresh = time.monotonic() - self._meta_at < DISCOVERY_TTL
            if self._meta and fresh and self._meta_issuer == settings.oidc_issuer:
                return self._meta
            url = _check_url(f"{settings.oidc_issuer}/.well-known/openid-configuration", "issuer")
            meta = _get_json(url)
            if str(meta.get("issuer", "")).rstrip("/") != settings.oidc_issuer:
                raise OidcError("provider", "discovery document names another issuer")
            for key in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
                _check_url(meta.get(key), key)
            self._meta, self._meta_at, self._meta_issuer = meta, time.monotonic(), settings.oidc_issuer
            self._keys, self._keys_at = {}, 0.0
            return meta

    def _refresh_keys(self, jwks_uri: str) -> None:
        keys: dict[str, jwt.PyJWK] = {}
        for jwk in _get_json(jwks_uri).get("keys", []):
            if not isinstance(jwk, dict) or jwk.get("use", "sig") != "sig":
                continue
            try:
                keys[str(jwk.get("kid", ""))] = jwt.PyJWK(jwk)
            except (jwt.PyJWKError, jwt.InvalidKeyError, ValueError, TypeError):
                continue  # unsupported key type (e.g. an RSA-OAEP encryption key)
        self._keys, self._keys_at = keys, time.monotonic()

    def key(self, kid: str) -> jwt.PyJWK:
        jwks_uri = self.metadata()["jwks_uri"]
        with self._lock:
            age = time.monotonic() - self._keys_at
            if not self._keys or age > JWKS_TTL or (kid not in self._keys and age > JWKS_MIN_REFRESH):
                try:
                    self._refresh_keys(jwks_uri)
                except OidcError:
                    if not self._keys:
                        raise
            key = self._keys.get(kid)
            if key is None and not kid and len(self._keys) == 1:
                key = next(iter(self._keys.values()))
            if key is None:
                raise OidcError("token", "ID token signed with an unknown key")
            return key


CACHE = _Cache()


# --- state cookie -------------------------------------------------------------------------------

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _state_key() -> bytes:
    return hmac.new(settings.secret_pepper.encode(), b"sqa-papers oidc state cookie", hashlib.sha256).digest()


def _sign(payload: dict) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    return f"{body}.{_b64(hmac.new(_state_key(), body.encode(), hashlib.sha256).digest())}"


def _unsign(cookie: str) -> dict:
    body, _, sig = (cookie or "").partition(".")
    expected = _b64(hmac.new(_state_key(), body.encode(), hashlib.sha256).digest())
    if not body or not hmac.compare_digest(sig, expected):
        raise OidcError("state", "sign-in state cookie missing or tampered with")
    payload = json.loads(_unb64(body))
    if not isinstance(payload, dict) or payload.get("exp", 0) < time.time():
        raise OidcError("state", "sign-in took too long; start again")
    return payload


def safe_next(target: str | None) -> str:
    """Only same-origin paths (no ``//host``, no backslashes) may follow the sign-in."""
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return "/"
    return target


# --- flow ---------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Start:
    url: str
    cookie: str


def begin(next_path: str | None = None) -> Start:
    meta = CACHE.metadata()
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    params = {
        "response_type": "code", "client_id": settings.oidc_client_id,
        "redirect_uri": settings.oidc_redirect_uri, "scope": settings.oidc_scopes,
        "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256",
    }
    cookie = _sign({"state": state, "nonce": nonce, "verifier": verifier, "next": safe_next(next_path),
                    "exp": int(time.time()) + STATE_TTL})
    sep = "&" if "?" in meta["authorization_endpoint"] else "?"
    return Start(url=f"{meta['authorization_endpoint']}{sep}{urlencode(params)}", cookie=cookie)


def _exchange(code: str, verifier: str) -> dict:
    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": settings.oidc_redirect_uri,
            "code_verifier": verifier}
    try:
        with _client() as client:
            resp = client.post(CACHE.metadata()["token_endpoint"], data=data,
                               auth=(settings.oidc_client_id, settings.oidc_client_secret))
        body = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise OidcError("provider", f"token request failed: {type(exc).__name__}") from exc
    if resp.status_code != 200 or not isinstance(body, dict) or not body.get("id_token"):
        raise OidcError("exchange", "the provider did not accept the authorization code")
    return body


def validate_id_token(token: str, nonce: str) -> dict:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise OidcError("token", "malformed ID token") from exc
    alg = header.get("alg")
    if alg not in ALGORITHMS:
        raise OidcError("token", f"unsupported ID token algorithm {alg!r}")
    key = CACHE.key(str(header.get("kid") or ""))
    try:
        claims = jwt.decode(
            token, key=key, algorithms=[alg], audience=settings.oidc_client_id,
            issuer=settings.oidc_issuer, leeway=LEEWAY,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise OidcError("token", f"ID token rejected: {exc}") from exc
    aud = claims["aud"]
    multi = isinstance(aud, list) and len(aud) > 1
    if (multi or "azp" in claims) and claims.get("azp") != settings.oidc_client_id:
        raise OidcError("token", "ID token was issued to another client (azp)")
    if not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
        raise OidcError("token", "ID token nonce does not match this sign-in")
    return claims


def _userinfo(access_token: str, sub: str) -> dict:
    url = _check_url(CACHE.metadata().get("userinfo_endpoint"), "userinfo_endpoint")
    info = _get_json(url, headers={"Authorization": f"Bearer {access_token}"})
    if info.get("sub") != sub:
        raise OidcError("token", "userinfo belongs to another subject")
    return info


def finish(code: str, state: str, cookie: str) -> tuple[dict, str]:
    """Complete the sign-in; returns (claims, next path). Raises OidcError."""
    saved = _unsign(cookie)
    if not state or not hmac.compare_digest(state, str(saved.get("state", ""))):
        raise OidcError("state", "state does not match this browser's sign-in")
    if not code:
        raise OidcError("exchange", "no authorization code")
    tokens = _exchange(code, str(saved["verifier"]))
    claims = validate_id_token(tokens["id_token"], str(saved["nonce"]))
    if settings.oidc_userinfo:
        claims = {**claims, **_userinfo(str(tokens.get("access_token", "")), claims["sub"])}
    return claims, safe_next(saved.get("next"))


def logout_url() -> str | None:
    """RP-initiated logout at the provider (``OIDC_LOGOUT``), back to the login page."""
    if not (settings.oidc_enabled and settings.oidc_logout):
        return None
    try:
        endpoint = CACHE.metadata().get("end_session_endpoint")
        endpoint = _check_url(endpoint, "end_session_endpoint") if endpoint else None
    except OidcError:
        return None
    if not endpoint:
        return None
    params = {"client_id": settings.oidc_client_id,
              "post_logout_redirect_uri": f"{settings.public_base_url}/login"}
    return f"{endpoint}{'&' if '?' in endpoint else '?'}{urlencode(params)}"
