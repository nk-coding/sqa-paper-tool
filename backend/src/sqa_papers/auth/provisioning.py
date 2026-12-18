"""Just-in-time accounts for OIDC sign-ins (Keycloak is the source of truth, llm-proxy ADR-0003).

- The account is found by the ID token's ``sub`` (``users.oidc_subject``), never by username or
  email: an OIDC identity is never linked to an existing local account.
- Display name, email and the username (``preferred_username``, lower-cased, made unique with a
  ``-2`` … suffix) follow the provider on every sign-in; so does the notification mail channel, which
  counts the directory e-mail as verified unless its owner typed another address (ADR 6 §5).
- Role: with ``OIDC_ADMIN_GROUP`` set, members of that group in the ``OIDC_GROUPS_CLAIM`` claim
  are admins and everybody else is a member, re-synced on every sign-in (removing someone from
  the group demotes them at their next sign-in). When the claim is missing altogether
  (misconfigured mapper or scope) the role stays as it is: a configuration error must not
  silently demote everyone. Without ``OIDC_ADMIN_GROUP`` (optional) roles are managed in the app:
  the instance's first OIDC account is admin, so somebody can hand out roles there; every later
  one starts as a member. ``sqa-papers set-role`` repairs a wrong start from the server side.
"""

from __future__ import annotations

import logging
import re

from .. import db
from ..config import settings
from ..notify import channels as notify_channels
from .models import User, user_from_row
from .oidc import OidcError

log = logging.getLogger(__name__)

USER_COLUMNS = "id, username, display_name, role, auth_source, disabled"
_UNSAFE = re.compile(r"[^a-z0-9._@-]+")


def groups_of(claims: dict) -> list[str] | None:
    """The groups claim (dotted path, e.g. ``realm_access.roles``); None when it is missing."""
    value: object = claims
    for part in settings.oidc_groups_claim.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(v) for v in value]
    return None


def _in_group(groups: list[str], group: str) -> bool:
    """Keycloak writes ``/name`` when "Full group path" is on; accept both spellings."""
    wanted = group.strip("/")
    return any(g == group or g.strip("/") == wanted for g in groups)


def role_for(claims: dict, current: str | None) -> str:
    groups = groups_of(claims)
    if not settings.oidc_admin_group or groups is None:
        return current or "member"
    return "admin" if _in_group(groups, settings.oidc_admin_group) else "member"


def _base_username(claims: dict) -> str:
    raw = str(claims.get("preferred_username") or str(claims.get("email") or "").split("@")[0] or "")
    name = _UNSAFE.sub("-", raw.strip().lower()).strip("-.")[:60]
    return name or "user"


def _display_name(claims: dict, fallback: str) -> str:
    full = " ".join(str(claims.get(k) or "").strip() for k in ("given_name", "family_name")).strip()
    return str(claims.get("name") or "").strip() or full or fallback


def _free_username(conn, base: str, user_id: str | None) -> str:
    """``base``, else ``base-2``, ``base-3`` …; a user keeps a name they already hold."""
    taken = {r["username"] for r in conn.execute(
        "SELECT username FROM users WHERE (username = %s OR username LIKE %s) AND id IS DISTINCT FROM %s",
        (base, base.replace("_", r"\_").replace("%", r"\%") + "-%", user_id),
    ).fetchall()}
    n = 1
    while (candidate := base if n == 1 else f"{base}-{n}") in taken:
        n += 1
    return candidate


def _keeps_name(current: str, base: str) -> bool:
    return current == base or re.fullmatch(re.escape(base) + r"-\d+", current) is not None


def _initial_role(conn, claims: dict) -> str:
    """The role of a new account: from the admin group when one is configured, else admin only while
    the instance has no admin who can sign in (an enabled OIDC admin; a local one only where the
    password form admits it: in plain OIDC mode a local bootstrap admin cannot sign in). The lock
    serialises concurrent first sign-ins until the insert commits."""
    if settings.oidc_admin_group:
        return role_for(claims, None)
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('sqa_papers.first_oidc_account'))")
    local_counts = settings.local_login_enabled or settings.emergency_local_admin
    sources = ["oidc", "local"] if local_counts else ["oidc"]
    found = conn.execute(
        "SELECT EXISTS (SELECT 1 FROM users WHERE role = 'admin' AND NOT disabled"
        " AND auth_source = ANY(%s)) AS found", (sources,)).fetchone()
    return "member" if found["found"] else "admin"


def _create(conn, sub: str, claims: dict) -> dict | None:
    username = _free_username(conn, _base_username(claims), None)
    return conn.execute(
        "INSERT INTO users (username, display_name, role, auth_source, oidc_subject, email)"
        f" VALUES (%s, %s, %s, 'oidc', %s, %s) ON CONFLICT DO NOTHING RETURNING {USER_COLUMNS}",
        (username, _display_name(claims, username), _initial_role(conn, claims), sub, claims.get("email")),
    ).fetchone()


def _update(conn, row: dict, claims: dict) -> dict:
    base = _base_username(claims)
    username = row["username"]
    if not _keeps_name(username, base):
        username = _free_username(conn, base, row["id"])
    role = role_for(claims, row["role"])
    if role != row["role"]:
        log.info("OIDC sign-in changes the role of user %s: %s -> %s", row["id"], row["role"], role)
    return conn.execute(
        f"UPDATE users SET username = %s, display_name = %s, email = %s, role = %s WHERE id = %s"
        f" RETURNING {USER_COLUMNS}",
        (username, _display_name(claims, username), claims.get("email"), role, row["id"]),
    ).fetchone()


def sync_user(claims: dict) -> User:
    """Create or update the account for these validated claims; raises OidcError when disabled."""
    sub = str(claims.get("sub") or "")
    if not sub:
        raise OidcError("token", "ID token has no subject")
    select = f"SELECT {USER_COLUMNS} FROM users WHERE oidc_subject = %s FOR UPDATE"
    with db.connection() as conn:
        row = conn.execute(select, (sub,)).fetchone()
        if row is None:
            # A concurrent first sign-in (same sub or same username) makes the insert a no-op.
            row = _create(conn, sub, claims) or conn.execute(select, (sub,)).fetchone()
            if row is None:
                raise OidcError("account", "could not create the account; try again")
            log.info("created OIDC account %s (%s)", row["username"], row["role"])
        elif not row["disabled"]:
            row = _update(conn, row, claims)
        if not row["disabled"]:  # the mail channel follows the directory e-mail (ADR 6 §5)
            notify_channels.follow_directory(conn, row["id"], claims.get("email"))
    if row["disabled"]:
        raise OidcError("disabled", "this account is disabled")
    return user_from_row(row)
