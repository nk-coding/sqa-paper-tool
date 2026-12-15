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
from .errors import Conflict, Forbidden, Invalid, NotFound
from .registry import role_rank

SHARE_RE = re.compile(r"^sqa_share_([A-Za-z0-9]{12})_([A-Za-z0-9_-]{20,})$")
LINK_ROLES = ("viewer", "commenter", "editor")  # migration 015 widened the CHECK
LINK_DAYS = 30  # ADR 3 §4: default and longest validity of a link; renewing starts it again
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


def may_manage(row: dict, role: str, user_id: str | None) -> bool:
    """Owners renew every link; others only the viewer and commenter links they created (ADR 3 §4)."""
    if role == "owner":
        return True
    return row["role"] != "editor" and user_id is not None and str(row["created_by"]) == str(user_id)


def create_link(conn, project_id: str, role: str, label: str, expires_days: int | None,
                created_by: str | None, *, creator_role: str = "owner") -> dict:
    """A new link; the response carries the full token and URL once (only the hash is stored).
    Only owners create ``editor`` links; every link expires after ``expires_days`` (default and at
    most ``LINK_DAYS``)."""
    if role not in LINK_ROLES:
        raise Invalid("role must be viewer, commenter or editor")
    if role == "editor" and creator_role != "owner":
        raise Forbidden("only the owner creates edit links")
    if expires_days is not None and not 1 <= expires_days <= LINK_DAYS:
        raise Invalid(f"expires_days must be between 1 and {LINK_DAYS}")
    prefix, secret, token = new_token()
    expires = datetime.now(UTC) + timedelta(days=expires_days or LINK_DAYS)
    row = conn.execute(
        "INSERT INTO project_share_links"
        " (project_id, role, prefix, secret_hash, label, created_by, expires_at)"
        f" VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {_COLS}",
        (project_id, role, prefix, hash_secret(secret), (label or "")[:200], created_by, expires),
    ).fetchone()
    return {**to_api(row), "token": token, "url": share_url(token)}


def list_links(conn, project_id: str, role: str = "owner", user_id: str | None = None) -> list[dict]:
    """Newest first, each with its creator's name and whether the caller may renew it."""
    rows = conn.execute(
        f"SELECT {', '.join('l.' + c for c in _COLS.split(', '))}, u.display_name AS creator_name"
        " FROM project_share_links l LEFT JOIN users u ON u.id = l.created_by"
        " WHERE l.project_id = %s ORDER BY l.created_at DESC",
        (project_id,),
    ).fetchall()
    return [{**to_api(r), "created_by_name": r["creator_name"], "renewable": may_manage(r, role, user_id)}
            for r in rows]


def renew_link(conn, project_id: str, link_id: str, role: str, user_id: str | None) -> dict:
    """Valid for ``LINK_DAYS`` from now again (an expired link works again; a revoked one stays off)."""
    row = conn.execute(f"SELECT {_COLS} FROM project_share_links WHERE id = %s AND project_id = %s",
                       (link_id, project_id)).fetchone()
    if row is None:
        raise NotFound("no such share link")
    if not may_manage(row, role, user_id):
        raise Forbidden("only the owner, or the creator of a view or comment link, renews it")
    if row["revoked_at"] is not None:
        raise Conflict("a revoked link cannot be renewed")
    row = conn.execute(
        f"UPDATE project_share_links SET expires_at = now() + make_interval(days => %s) WHERE id = %s"
        f" RETURNING {_COLS}", (LINK_DAYS, link_id)).fetchone()
    return to_api(row)


def revoke_link(conn, project_id: str, link_id: str) -> None:
    row = conn.execute(
        "UPDATE project_share_links SET revoked_at = coalesce(revoked_at, now())"
        " WHERE id = %s AND project_id = %s RETURNING id",
        (link_id, project_id),
    ).fetchone()
    if row is None:
        raise NotFound("no such share link")
    events.publish_access(conn, project_id, share_link_id=link_id)  # live connections re-check


def revoke_links_of_member(conn, project_id: str, user_id: str, new_role: str | None) -> list[str]:
    """Before a member is removed (``new_role`` None) or demoted: revoke the active links they created
    (ADR 3 §4); live connections of those links re-check. A promotion or the same role keeps them."""
    old = conn.execute("SELECT role FROM project_members WHERE project_id = %s AND user_id = %s",
                       (project_id, user_id)).fetchone()
    if old is None or (new_role is not None and role_rank(new_role) >= role_rank(old["role"])):
        return []
    rows = conn.execute(
        "UPDATE project_share_links SET revoked_at = now()"
        " WHERE project_id = %s AND created_by = %s AND revoked_at IS NULL RETURNING id",
        (project_id, user_id)).fetchall()
    for r in rows:
        events.publish_access(conn, project_id, share_link_id=r["id"])
    return [str(r["id"]) for r in rows]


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
