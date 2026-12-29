"""Personal git tokens ``sqa_git_<prefix>_<secret>`` (ADR 13, docs/develop/auth.md#personal-git-tokens).

One token is one person's login to the git repositories of all their projects: the role is the
person's current membership in the project they open. They open ``/git/`` and nothing else:
``tokens.principal_for_token`` (MCP, REST) neither parses the prefix nor accepts a token without a
project. Stored in ``api_tokens`` with ``kind = 'git'``, hashed like agent tokens; always expiring.
"""

from __future__ import annotations

import hmac
import re
from datetime import UTC, datetime, timedelta

from .. import db
from .models import User, user_from_row
from .tokens import LAST_USED_INTERVAL, TokenLimitError, hash_secret, new_secret

PREFIX = "sqa_git_"
TOKEN_RE = re.compile(r"^sqa_git_([A-Za-z0-9]{12})_([A-Za-z0-9_-]{20,})$")
DEFAULT_DAYS = 180
MAX_DAYS = 365
MAX_ACTIVE = 20  # per person: about one per computer, renewed twice a year

_COLS = "id, name, prefix, created_at, expires_at, last_used_at"


def is_git_token(value: str) -> bool:
    return value.strip().startswith(PREFIX)


def _public(row: dict) -> dict:
    return {**{k: row[k] for k in _COLS.split(", ")}, "id": str(row["id"])}


def require_room(conn, user_id: str) -> None:
    """``TokenLimitError`` when the person has ``MAX_ACTIVE`` valid tokens already."""
    active = conn.execute("SELECT count(*) AS n FROM api_tokens WHERE user_id = %s AND kind = 'git'"
                          " AND revoked_at IS NULL AND expires_at > now()", (user_id,)).fetchone()["n"]
    if active >= MAX_ACTIVE:
        raise TokenLimitError(f"at most {MAX_ACTIVE} active git tokens per user; revoke one first")


def create(conn, user_id: str, name: str, days: int = DEFAULT_DAYS) -> dict:
    """``{token, secret}``; the full secret is returned this once."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("sqa-tokens:" + str(user_id),))
    require_room(conn, user_id)
    prefix, secret = new_secret()
    row = conn.execute(
        "INSERT INTO api_tokens (user_id, kind, name, prefix, secret_hash, scopes, expires_at)"
        f" VALUES (%s, 'git', %s, %s, %s, ARRAY['git'], %s) RETURNING {_COLS}",
        (user_id, name, prefix, hash_secret(secret), datetime.now(UTC) + timedelta(days=days)),
    ).fetchone()
    return {"token": _public(row), "secret": f"{PREFIX}{prefix}_{secret}"}


def of_user(user_id: str) -> list[dict]:
    """The person's tokens, expired ones included, revoked ones not."""
    with db.connection() as conn:
        rows = conn.execute(f"SELECT {_COLS} FROM api_tokens WHERE user_id = %s AND kind = 'git'"
                            " AND revoked_at IS NULL ORDER BY created_at DESC", (user_id,)).fetchall()
    return [_public(r) for r in rows]


def revoke(user_id: str, token_id: str) -> bool:
    with db.connection() as conn:
        return conn.execute("UPDATE api_tokens SET revoked_at = now() WHERE id = %s AND user_id = %s"
                            " AND kind = 'git' AND revoked_at IS NULL", (token_id, user_id)).rowcount == 1


def owner_of(token: str) -> tuple[User, str] | None:
    """``(person, token id)`` of a valid token: not revoked or expired, of an enabled user."""
    m = TOKEN_RE.match(token.strip())
    if m is None:
        return None
    with db.connection() as conn:
        row = conn.execute(
            "SELECT t.id AS token_id, t.secret_hash, t.last_used_at, u.id, u.username, u.display_name, u.role"
            " FROM api_tokens t JOIN users u ON u.id = t.user_id WHERE t.prefix = %s AND t.kind = 'git'"
            " AND t.revoked_at IS NULL AND t.expires_at > now() AND NOT u.disabled", (m.group(1),)).fetchone()
        if row is None or not hmac.compare_digest(row["secret_hash"], hash_secret(m.group(2))):
            return None
        last = row["last_used_at"]
        if last is None or datetime.now(UTC) - last > LAST_USED_INTERVAL:
            conn.execute("UPDATE api_tokens SET last_used_at = now() WHERE id = %s", (row["token_id"],))
    return user_from_row(row), str(row["token_id"])
