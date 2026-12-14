"""Share links ``sqa_share_<prefix>_<secret>``: prefix is the lookup key, the secret is stored hashed
with the same HMAC + pepper scheme as agent tokens (``auth.tokens.hash_secret``)."""

from __future__ import annotations

import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from ..auth.tokens import LAST_USED_INTERVAL, hash_secret
from ..config import settings
from . import events
from .errors import Invalid, NotFound

SHARE_RE = re.compile(r"^sqa_share_([A-Za-z0-9]{12})_([A-Za-z0-9_-]{20,})$")
LINK_ROLES = ("viewer", "commenter", "editor")  # migration 015 widened the CHECK
_ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
_COLS = "id, project_id, role, prefix, label, created_by, created_at, expires_at, revoked_at, last_used_at"


def parse(token: str) -> tuple[str, str] | None:
    m = SHARE_RE.match((token or "").strip())
    return (m.group(1), m.group(2)) if m else None


def new_token() -> tuple[str, str, str]:
    """(prefix, secret, full token)."""
    prefix = "".join(secrets.choice(_ALPHABET) for _ in range(12))
    secret = secrets.token_urlsafe(32)
    return prefix, secret, f"sqa_share_{prefix}_{secret}"


def share_url(token: str) -> str:
    return f"{settings.public_base_url}/s/{token}"


def to_api(row: dict) -> dict:
    return {"id": str(row["id"]), "project_id": str(row["project_id"]), "role": row["role"],
            "prefix": row["prefix"], "label": row["label"],
            "created_by": str(row["created_by"]) if row["created_by"] else None,
            "created_at": row["created_at"], "expires_at": row["expires_at"],
            "revoked_at": row["revoked_at"], "last_used_at": row["last_used_at"]}


def create_link(conn, project_id: str, role: str, label: str, expires_days: int | None,
                created_by: str | None) -> dict:
    """A new link; the response carries the full token and URL once (only the hash is stored)."""
    if role not in LINK_ROLES:
        raise Invalid("role must be viewer, commenter or editor")
    if expires_days is not None and not 1 <= expires_days <= 3650:
        raise Invalid("expires_days must be between 1 and 3650")
    prefix, secret, token = new_token()
    expires = datetime.now(UTC) + timedelta(days=expires_days) if expires_days else None
    row = conn.execute(
        "INSERT INTO project_share_links"
        " (project_id, role, prefix, secret_hash, label, created_by, expires_at)"
        f" VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {_COLS}",
        (project_id, role, prefix, hash_secret(secret), (label or "")[:200], created_by, expires),
    ).fetchone()
    return {**to_api(row), "token": token, "url": share_url(token)}


def list_links(conn, project_id: str) -> list[dict]:
    rows = conn.execute(
        f"SELECT {_COLS} FROM project_share_links WHERE project_id = %s ORDER BY created_at DESC",
        (project_id,),
    ).fetchall()
    return [to_api(r) for r in rows]


def revoke_link(conn, project_id: str, link_id: str) -> None:
    row = conn.execute(
        "UPDATE project_share_links SET revoked_at = coalesce(revoked_at, now())"
        " WHERE id = %s AND project_id = %s RETURNING id",
        (link_id, project_id),
    ).fetchone()
    if row is None:
        raise NotFound("no such share link")
    events.publish_access(conn, project_id, share_link_id=link_id)  # live connections re-check


def resolve_share_token(conn, token: str) -> dict | None:
    """The active link row for a full token (not revoked, not expired), else None.

    Updates ``last_used_at`` at most once a minute.
    """
    parsed = parse(token)
    if parsed is None:
        return None
    prefix, secret = parsed
    row = conn.execute(
        f"SELECT {_COLS}, secret_hash FROM project_share_links"
        " WHERE prefix = %s AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at > now())",
        (prefix,),
    ).fetchone()
    if row is None or not hmac.compare_digest(row.pop("secret_hash"), hash_secret(secret)):
        return None
    last = row["last_used_at"]
    if last is None or datetime.now(UTC) - last > LAST_USED_INTERVAL:
        conn.execute("UPDATE project_share_links SET last_used_at = now() WHERE id = %s", (row["id"],))
    return row
