"""Browser sign-in for git (ADR 13): OAuth 2.0 authorization code flow with PKCE for credential helpers.

A git credential helper (Git Credential Manager, git-credential-oauth) opens the app's
``/authorize-git`` page; the signed-in person approves; the helper exchanges the code for an ordinary
personal git token (:mod:`.git_tokens`). The helper is a public client on the person's computer, so
there is no client secret: PKCE (S256, required) binds the code to the helper that asked, and the code
is only ever sent to a loopback address (RFC 8252). No refresh tokens: an expired token opens the
browser again.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode, urlsplit

from .. import db
from ..config import settings
from . import git_tokens
from .tokens import hash_secret

CLIENT_ID = "sqa-paper-tool"
AUTHORIZE_PAGE = "/authorize-git"  # the frontend's route (router.ts), outside /git/, which is git's own
TOKEN_PATH = "/api/git/signin/token"
CODE_TTL = timedelta(minutes=5)
_CHALLENGE = re.compile(r"^[A-Za-z0-9_-]{43}$")
_VERIFIER = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")
_LOOPBACK = {"127.0.0.1", "::1", "localhost"}


class BadRequest(ValueError):
    """A sign-in request this server does not accept."""


@dataclass(frozen=True)
class SignInRequest:
    client_id: str
    response_type: str
    redirect_uri: str
    state: str
    code_challenge: str
    code_challenge_method: str


def setup() -> dict:
    """What a credential helper has to know about this server (the copyable commands)."""
    base = settings.public_base_url.rstrip("/")
    parts = urlsplit(base)
    return {"origin": f"{parts.scheme}://{parts.netloc}", "client_id": CLIENT_ID,
            "authorize_url": f"{base}{AUTHORIZE_PAGE}", "token_url": f"{base}{TOKEN_PATH}"}


def _is_loopback(uri: str) -> bool:
    try:
        parts = urlsplit(uri)
        port_ok = parts.port is None or parts.port > 0
    except ValueError:
        return False
    return (parts.scheme == "http" and parts.hostname in _LOOPBACK and port_ok and "#" not in uri
            and parts.username is None and parts.password is None and uri.isascii() and uri.isprintable())


def check(req: SignInRequest) -> None:
    ok = (req.client_id == CLIENT_ID and req.response_type == "code" and bool(req.state)
          and req.code_challenge_method == "S256" and _CHALLENGE.match(req.code_challenge)
          and _is_loopback(req.redirect_uri))
    if not ok:
        raise BadRequest("this git sign-in request is not valid for this server")


def _back(req: SignInRequest, **params: str) -> str:
    sep = "&" if "?" in req.redirect_uri else "?"
    return f"{req.redirect_uri}{sep}{urlencode({**params, 'state': req.state})}"


def decline(req: SignInRequest) -> str:
    """Where the browser goes when the person says no."""
    check(req)
    return _back(req, error="access_denied")


def approve(req: SignInRequest, user_id: str) -> str:
    """Issue a code for the person → where the browser takes it. ``TokenLimitError`` when they are full."""
    check(req)
    code = secrets.token_urlsafe(32)
    with db.connection() as conn:
        git_tokens.require_room(conn, user_id)
        conn.execute("DELETE FROM git_signin_codes WHERE expires_at < now()")
        conn.execute("INSERT INTO git_signin_codes (code_hash, user_id, redirect_uri, code_challenge,"
                     " expires_at) VALUES (%s, %s, %s, %s, %s)",
                     (hash_secret(code), user_id, req.redirect_uri, req.code_challenge,
                      datetime.now(UTC) + CODE_TTL))
    return _back(req, code=code)


def _verifies(verifier: str, challenge: str) -> bool:
    if not _VERIFIER.match(verifier):
        return False
    digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return hmac.compare_digest(digest, challenge)


def redeem(code: str, redirect_uri: str, verifier: str) -> dict | None:
    """The new token (:func:`git_tokens.create`) for a code, or None. Any attempt uses the code up."""
    with db.connection() as conn:
        row = conn.execute(
            "DELETE FROM git_signin_codes c USING users u WHERE c.code_hash = %s AND u.id = c.user_id"
            " RETURNING c.user_id, c.redirect_uri, c.code_challenge,"
            " c.expires_at > now() AND NOT u.disabled AS ok",
            (hash_secret(code),)).fetchone()
    if row is None or not row["ok"] or row["redirect_uri"] != redirect_uri \
            or not _verifies(verifier, row["code_challenge"]):
        return None
    with db.connection() as conn:
        return git_tokens.create(conn, str(row["user_id"]), f"Browser sign-in {datetime.now(UTC):%Y-%m-%d}")
