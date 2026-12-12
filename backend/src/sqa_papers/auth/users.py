"""Account management: create, list, update, authenticate, first-run bootstrap."""

from __future__ import annotations

import logging

from psycopg.errors import UniqueViolation

from .. import db
from ..config import settings
from .models import ROLES, User, user_from_row
from .passwords import burn_verify, check_strength, hash_password, needs_rehash, verify_password

log = logging.getLogger(__name__)

PUBLIC_COLUMNS = "id, username, display_name, role, disabled, created_at, auth_source, email"


class UserError(ValueError):
    """A request that cannot be fulfilled (duplicate name, weak password, unknown role)."""


def public_row(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "username": row["username"],
        "display_name": row["display_name"] or row["username"],
        "role": row["role"],
        "disabled": row["disabled"],
        "created_at": row["created_at"],
        "auth_source": row.get("auth_source") or "local",
        "email": row.get("email"),
    }


def create_user(username: str, password: str, display_name: str = "", role: str = "member") -> dict:
    username = username.strip().lower()
    if not username:
        raise UserError("username required")
    if role not in ROLES:
        raise UserError(f"unknown role {role}")
    if err := check_strength(password):
        raise UserError(err)
    try:
        with db.connection() as conn:
            row = conn.execute(
                f"INSERT INTO users (username, display_name, password_hash, role)"
                f" VALUES (%s, %s, %s, %s) RETURNING {PUBLIC_COLUMNS}",
                (username, display_name.strip() or username, hash_password(password), role),
            ).fetchone()
    except UniqueViolation as exc:
        raise UserError(f"user {username} exists") from exc
    return public_row(row)


def set_role(username: str, role: str) -> dict:
    """Give the account ``username`` (local or OIDC) the app role ``role`` (server-side repair)."""
    with db.connection() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = %s", (username,)).fetchone()
    if row is None:
        raise UserError(f"no account {username}")
    updated = update_user(str(row["id"]), {"role": role})
    assert updated is not None
    return updated


def list_users() -> list[dict]:
    with db.connection() as conn:
        rows = conn.execute(f"SELECT {PUBLIC_COLUMNS} FROM users ORDER BY username").fetchall()
    return [public_row(r) for r in rows]


def update_user(user_id: str, changes: dict) -> dict | None:
    sets, params = [], []
    if "display_name" in changes and changes["display_name"] is not None:
        sets.append("display_name = %s")
        params.append(changes["display_name"].strip())
    if changes.get("role") is not None:
        if changes["role"] not in ROLES:
            raise UserError(f"unknown role {changes['role']}")
        sets.append("role = %s")
        params.append(changes["role"])
    if changes.get("disabled") is not None:
        sets.append("disabled = %s")
        params.append(bool(changes["disabled"]))
    if changes.get("password"):
        if err := check_strength(changes["password"]):
            raise UserError(err)
        if _auth_source(user_id) == "oidc":
            raise UserError("this account signs in via OIDC and has no password")
        sets.append("password_hash = %s")
        params.append(hash_password(changes["password"]))
    with db.connection() as conn:
        if sets:
            conn.execute(f"UPDATE users SET {', '.join(sets)} WHERE id = %s", (*params, user_id))
            if changes.get("disabled") or changes.get("password"):
                conn.execute("DELETE FROM sessions WHERE user_id = %s", (user_id,))
        row = conn.execute(f"SELECT {PUBLIC_COLUMNS} FROM users WHERE id = %s", (user_id,)).fetchone()
    return public_row(row) if row else None


def _auth_source(user_id: str) -> str | None:
    with db.connection() as conn:
        row = conn.execute("SELECT auth_source FROM users WHERE id = %s", (user_id,)).fetchone()
    return row["auth_source"] if row else None


def authenticate(username: str, password: str) -> User | None:
    """Local accounts only: OIDC accounts have no password and never sign in here."""
    with db.connection() as conn:
        row = conn.execute(
            "SELECT id, username, display_name, role, auth_source, password_hash FROM users"
            " WHERE username = %s AND NOT disabled AND auth_source = 'local'",
            (username.strip().lower(),),
        ).fetchone()
        if row is None:
            burn_verify(password)  # same latency as a wrong password for an existing user
            return None
        if not verify_password(row["password_hash"], password):
            return None
        if needs_rehash(row["password_hash"]):
            conn.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s", (hash_password(password), row["id"])
            )
    return user_from_row(row)


def change_password(user_id: str, old: str, new: str) -> bool:
    with db.connection() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = %s", (user_id,)).fetchone()
    if row is None or not row["password_hash"] or not verify_password(row["password_hash"], old):
        return False
    update_user(user_id, {"password": new})
    return True


def user_count() -> int:
    with db.connection() as conn:
        return conn.execute("SELECT count(*) AS n FROM users").fetchone()["n"]


def bootstrap_admin() -> None:
    """First run: create ADMIN_USERNAME/ADMIN_PASSWORD as admin if there are no accounts yet."""
    if user_count() > 0:
        return
    if not (settings.admin_username and settings.admin_password):
        if settings.oidc_enabled:
            log.info("no accounts yet: the first OIDC sign-in creates one (admins: OIDC_ADMIN_GROUP, "
                     "or without it the first OIDC account)")
            return
        log.warning("no accounts yet: run `sqa-papers create-admin` or set ADMIN_USERNAME/ADMIN_PASSWORD")
        return
    create_user(settings.admin_username, settings.admin_password, role="admin")
    log.info("created first admin account %s", settings.admin_username)
