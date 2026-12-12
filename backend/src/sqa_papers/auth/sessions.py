"""Server-side sessions: the cookie holds an opaque random value, the DB only its sha256."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from .. import db
from ..config import settings
from .models import User, user_from_row

TOUCH_INTERVAL = timedelta(minutes=5)


def hash_value(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def create_session(user_id: str) -> str:
    """Start a session; returns the cookie value (never stored)."""
    value = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(days=settings.session_days)
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO sessions (id_hash, user_id, expires_at) VALUES (%s, %s, %s)",
            (hash_value(value), user_id, expires),
        )
    return value


def user_for_session(value: str) -> User | None:
    if not value:
        return None
    with db.connection() as conn:
        row = conn.execute(
            "SELECT u.id, u.username, u.display_name, u.role, u.auth_source, s.last_seen_at, s.id_hash"
            " FROM sessions s JOIN users u ON u.id = s.user_id"
            " WHERE s.id_hash = %s AND s.expires_at > now() AND NOT u.disabled",
            (hash_value(value),),
        ).fetchone()
        if row is None:
            return None
        if datetime.now(UTC) - row["last_seen_at"] > TOUCH_INTERVAL:
            conn.execute("UPDATE sessions SET last_seen_at = now() WHERE id_hash = %s", (row["id_hash"],))
    return user_from_row(row)


def end_session(value: str) -> None:
    with db.connection() as conn:
        conn.execute("DELETE FROM sessions WHERE id_hash = %s", (hash_value(value),))


def end_all_sessions(user_id: str, keep: str | None = None) -> None:
    """Sign a user out everywhere (e.g. after a password change), optionally keeping one session."""
    with db.connection() as conn:
        conn.execute(
            "DELETE FROM sessions WHERE user_id = %s AND id_hash <> %s",
            (user_id, hash_value(keep) if keep else ""),
        )


def purge_expired() -> None:
    with db.connection() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < now()")
