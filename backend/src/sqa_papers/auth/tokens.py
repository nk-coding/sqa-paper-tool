"""Agent tokens ``sqa_pat_<prefix>_<secret>``: prefix is the lookup key, the secret is stored hashed.

Every token belongs to one project (``api_tokens.project_id``) and sees only that project; legacy
user-wide tokens (no project) are rejected. A token works only while its user is a member of the
project. The full token is returned once at creation. Hashing uses HMAC-SHA256 with the server
pepper: the secret is 256 bits of randomness, so a slow hash adds nothing but latency.
A person's own login to git is another kind of token (:mod:`.git_tokens`), never valid here.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from .. import db
from ..config import settings
from .models import ALL_SCOPES, SCOPES, Principal, user_from_row

TOKEN_RE = re.compile(r"^sqa_pat_([A-Za-z0-9]{12})_([A-Za-z0-9_-]{20,})$")
LAST_USED_INTERVAL = timedelta(minutes=1)


def hash_secret(secret: str) -> str:
    return hmac.new(settings.secret_pepper.encode(), secret.encode(), hashlib.sha256).hexdigest()


def parse_token(token: str) -> tuple[str, str] | None:
    m = TOKEN_RE.match(token.strip())
    return (m.group(1), m.group(2)) if m else None


def new_secret() -> tuple[str, str]:
    """(prefix = the public lookup key, secret)."""
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    prefix = "".join(secrets.choice(alphabet) for _ in range(12))
    return prefix, secrets.token_urlsafe(32)


def new_token() -> tuple[str, str, str]:
    """(prefix, secret, full token)."""
    prefix, secret = new_secret()
    return prefix, secret, f"sqa_pat_{prefix}_{secret}"


def normalise_scopes(scopes: list[str] | None) -> list[str]:
    """The stored scope list in ``SCOPES`` order; ``["all"]`` (alone or with others) means every scope."""
    wanted = scopes or ["read"]
    if ALL_SCOPES in wanted:
        return list(SCOPES)
    bad = [s for s in wanted if s not in SCOPES]
    if bad:
        raise ValueError(f"unknown scopes: {', '.join(bad)}")
    return [s for s in SCOPES if s in wanted]


TOKEN_COLS = "id, project_id, name, prefix, scopes, created_at, expires_at, last_used_at, revoked_at"


class TokenLimitError(Exception):
    """The user already has ``MAX_TOKENS_PER_USER`` active tokens."""


def create_token(user_id: str, name: str, scopes: list[str] | None, expires_days: int | None, *,
                 project_id: str) -> dict:
    prefix, secret, full = new_token()
    expires = datetime.now(UTC) + timedelta(days=expires_days) if expires_days else None
    scope_list = normalise_scopes(scopes)
    with db.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("sqa-tokens:" + str(user_id),))
        active = conn.execute(
            "SELECT count(*) AS n FROM api_tokens WHERE user_id = %s AND kind = 'agent'"
            " AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > now())",
            (user_id,),
        ).fetchone()["n"]
        if active >= settings.max_tokens_per_user:
            raise TokenLimitError(
                f"at most {settings.max_tokens_per_user} active tokens per user; revoke one first"
            )
        row = conn.execute(
            "INSERT INTO api_tokens (user_id, project_id, name, prefix, secret_hash, scopes, expires_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)"
            f" RETURNING {TOKEN_COLS}",
            (user_id, str(project_id), name, prefix, hash_secret(secret), scope_list, expires),
        ).fetchone()
    return {"token": public_token(row), "secret": full}


def public_token(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "project_id": str(row["project_id"]) if row.get("project_id") else None,
        "name": row["name"],
        "prefix": row["prefix"],
        "scopes": list(row["scopes"]),
        "created_at": row["created_at"],
        "expires_at": row["expires_at"],
        "last_used_at": row["last_used_at"],
        "revoked_at": row["revoked_at"],
    }


def principal_for_token(token: str) -> Principal | None:
    """The principal of a valid token: not revoked or expired, of an enabled user who is still a member
    of the token's project. Legacy tokens without a project are rejected."""
    parsed = parse_token(token)
    if parsed is None:
        return None
    prefix, secret = parsed
    with db.connection() as conn:
        row = conn.execute(
            "SELECT t.id AS token_id, t.project_id, t.secret_hash, t.scopes, t.last_used_at,"
            " u.id, u.username, u.display_name, u.role"
            " FROM api_tokens t JOIN users u ON u.id = t.user_id"
            " JOIN project_members m ON m.project_id = t.project_id AND m.user_id = t.user_id"
            " WHERE t.prefix = %s AND t.kind = 'agent' AND t.revoked_at IS NULL AND NOT u.disabled"
            " AND (t.expires_at IS NULL OR t.expires_at > now())",
            (prefix,),
        ).fetchone()
        if row is None or not hmac.compare_digest(row["secret_hash"], hash_secret(secret)):
            return None
        last = row["last_used_at"]
        if last is None or datetime.now(UTC) - last > LAST_USED_INTERVAL:
            conn.execute("UPDATE api_tokens SET last_used_at = now() WHERE id = %s", (row["token_id"],))
    return Principal(user=user_from_row(row), token_id=str(row["token_id"]), scopes=tuple(row["scopes"]),
                     project_id=str(row["project_id"]))
