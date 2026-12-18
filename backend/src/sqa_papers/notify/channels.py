"""A person's external channels, their addresses and verification (ADR 6 §5).

- **Mail** follows the directory e-mail (copied at every sign-in, :func:`follow_directory`), which counts
  as verified. A typed address is unverified until the person opens the confirmation link (random
  token, stored hashed, 24 h, single use) while signed in as themselves.
- **Rocket.Chat**: the person types their RC username (prefilled with their sign-in username); the bot
  sends a 6-digit code (hashed, 15 min, at most 5 attempts) that they type into the account section.
- At most :data:`CONFIRMATIONS_PER_DAY` confirmation messages per person and day, so the app cannot be
  used to message arbitrary addresses. Changing an address clears its verification.
- The API never sends: a confirmation is queued in ``notification_deliveries`` for the worker, which
  clears the secret once it went out. Nothing but a confirmation goes to an unverified address.
"""

from __future__ import annotations

import hmac
import re
import secrets
from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..access.common import jsonable
from ..auth.tokens import hash_secret
from . import transports

CHANNELS = transports.CHANNELS
CADENCES = ("soon", "hourly", "daily", "off")
LANGUAGES = ("de", "en")
CONFIRMATIONS_PER_DAY = 5
LINK_VALID = timedelta(hours=24)
CODE_VALID = timedelta(minutes=15)
CODE_ATTEMPTS = 5
_MAIL = re.compile(r"[^@\s<>,;:\"()\[\]\\]{1,64}"
                   r"@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9-]+)+")
_RC_USER = re.compile(r"[A-Za-z0-9._-]{1,64}")


class ChannelError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status, self.detail = status, detail


def _row(conn, user_id: str, channel: str, lock: bool = False) -> dict | None:
    return conn.execute("SELECT *, code_expires_at < now() AS expired FROM notify_channels "
                        "WHERE user_id = %s AND channel = %s"
                        + (" FOR UPDATE" if lock else ""), (str(user_id), channel)).fetchone()


def _user(conn, user_id: str) -> dict:
    return conn.execute("SELECT username, email FROM users WHERE id = %s", (str(user_id),)).fetchone()


def follow_directory(conn, user_id: str, email: str | None) -> None:
    """Sign-in: the mail channel follows the directory e-mail (verified) unless the person typed their own."""
    email = (email or "").strip()
    conn.execute(
        "INSERT INTO notify_channels AS c (user_id, channel, address, verified_at, active_since) "
        "VALUES (%(u)s, 'mail', %(a)s, CASE WHEN %(a)s <> '' THEN now() END, "
        "        CASE WHEN %(a)s <> '' THEN now() END) "
        "ON CONFLICT (user_id, channel) DO UPDATE SET address = excluded.address, "
        "  verified_at = CASE WHEN excluded.address = '' THEN NULL "
        "    WHEN c.address = excluded.address THEN coalesce(c.verified_at, now()) ELSE now() END,"
        "  active_since = CASE WHEN c.address = excluded.address AND c.verified_at IS NOT NULL "
        "                      THEN c.active_since ELSE now() END "
        "WHERE NOT c.own_address AND (c.address <> excluded.address OR c.verified_at IS NULL)",
        {"u": str(user_id), "a": email})


def _default(user: dict, channel: str) -> dict:
    """A channel never saved: mail on the directory e-mail, which counts as verified."""
    address = (user["email"] or "").strip() if channel == "mail" else ""
    return {"channel": channel, "address": address, "own_address": False,
            "verified_at": "directory" if address else None, "cadence": "soon", "daily_hour": 8,
            "timezone": "Europe/Berlin", "language": "de", "code_expires_at": None, "paused_at": None,
            "pause_reason": None}


def _view(row: dict, directory: str, username: str) -> dict:
    waiting = bool(row.get("code_expires_at")) and not row.get("expired") and row["verified_at"] is None
    return jsonable({
        "channel": row["channel"], "available": transports.available(row["channel"]),
        "address": row["address"], "own_address": row["own_address"],
        "suggested_address": directory if row["channel"] == "mail" else username,
        "verified": row["verified_at"] is not None and bool(row["address"]), "waiting": waiting,
        "cadence": row["cadence"], "daily_hour": row["daily_hour"], "timezone": row["timezone"],
        "language": row["language"], "paused": row["paused_at"] is not None,
        "pause_reason": row["pause_reason"]})


def view(conn, user_id: str) -> list[dict]:
    user = _user(conn, user_id)
    return [_view(_row(conn, user_id, ch) or _default(user, ch), user["email"] or "", user["username"])
            for ch in CHANNELS]


def _check(channel: str, changes: dict) -> None:
    if channel not in CHANNELS:
        raise ChannelError(404, "unknown channel")
    if changes.get("cadence") is not None and changes["cadence"] not in CADENCES:
        raise ChannelError(422, "cadence must be soon, hourly, daily or off")
    if changes.get("language") is not None and changes["language"] not in LANGUAGES:
        raise ChannelError(422, "language must be de or en")
    if changes.get("timezone") is not None:
        try:
            ZoneInfo(changes["timezone"])
        except (ZoneInfoNotFoundError, ValueError):
            raise ChannelError(422, "unknown time zone") from None


def normal_address(channel: str, raw: str) -> str:
    """The address as stored ('' clears it); ChannelError when it is not one."""
    value = raw.strip().removeprefix("@") if channel == "rocketchat" else raw.strip()
    if not value:
        return ""
    pattern = _MAIL if channel == "mail" else _RC_USER
    if len(value) > 254 or not pattern.fullmatch(value):
        raise ChannelError(422, f"not a valid {'e-mail address' if channel == 'mail' else 'username'}")
    return value


def _new_address(conn, user_id: str, channel: str, raw: str) -> dict:
    """Columns for a changed address: the directory e-mail (or '') is verified at once, anything typed
    waits for its confirmation."""
    address = normal_address(channel, raw)
    directory = (_user(conn, user_id)["email"] or "").strip()
    if channel == "mail" and (not address or address.lower() == directory.lower()):
        verified = bool(directory)
        return {"address": directory, "own_address": False, "verified": verified}
    return {"address": address, "own_address": bool(address), "verified": False}


_SAVE = """INSERT INTO notify_channels AS c (user_id, channel, address, own_address, verified_at,
    active_since, cadence, daily_hour, timezone, language)
VALUES (%(u)s, %(ch)s, %(address)s, %(own)s, CASE WHEN %(verified)s THEN now() END,
        CASE WHEN %(verified)s THEN now() END, %(cadence)s, %(hour)s, %(tz)s, %(lang)s)
ON CONFLICT (user_id, channel) DO UPDATE SET address = excluded.address, own_address = excluded.own_address,
    verified_at = CASE WHEN c.address = excluded.address THEN c.verified_at ELSE excluded.verified_at END,
    active_since = CASE WHEN c.address = excluded.address THEN c.active_since ELSE excluded.active_since END,
    code_hash = CASE WHEN c.address = excluded.address THEN c.code_hash END,
    code_expires_at = CASE WHEN c.address = excluded.address THEN c.code_expires_at END,
    cadence = excluded.cadence, daily_hour = excluded.daily_hour, timezone = excluded.timezone,
    language = excluded.language, failures = 0, paused_at = NULL, pause_reason = NULL"""


def update(conn, user_id: str, channel: str, changes: dict) -> dict:
    """Save a channel (address, cadence, daily_hour, timezone, language; None keeps a value). Saving
    resumes a paused channel; a new typed address is sent its confirmation when the channel is available."""
    _check(channel, changes)
    current = _row(conn, user_id, channel, lock=True) or _default(_user(conn, user_id), channel)
    addr = {"address": current["address"], "own_address": current["own_address"],
            "verified": current["verified_at"] is not None}
    changed = changes.get("address") is not None and changes["address"].strip() != current["address"]
    if changed:
        addr = _new_address(conn, user_id, channel, changes["address"])
    pick = {k: changes.get(k) if changes.get(k) is not None else current[k]
            for k in ("cadence", "daily_hour", "timezone", "language")}
    conn.execute(_SAVE, {"u": str(user_id), "ch": channel, "address": addr["address"],
                         "own": addr["own_address"], "verified": addr["verified"], "cadence": pick["cadence"],
                         "hour": pick["daily_hour"], "tz": pick["timezone"], "lang": pick["language"]})
    if changed and addr["address"] and not addr["verified"] and transports.available(channel):
        request_confirmation(conn, user_id, channel)
    return next(c for c in view(conn, user_id) if c["channel"] == channel)


def _sent_today(conn, user_id: str) -> int:
    row = conn.execute("SELECT count(*) AS n FROM notification_deliveries WHERE user_id = %s AND kind = "
                       "'confirm' AND created_at > now() - interval '1 day'", (str(user_id),)).fetchone()
    return int(row["n"])


def request_confirmation(conn, user_id: str, channel: str) -> None:
    """Queue the confirmation of the channel's unverified address (a link by mail, a code by DM)."""
    row = _row(conn, user_id, channel, lock=True)
    if row is None or not row["address"]:
        raise ChannelError(409, "enter an address first")
    if row["verified_at"] is not None:
        raise ChannelError(409, "this address is verified already")
    if not transports.available(channel):
        raise ChannelError(409, "this channel is not enabled on this server")
    if _sent_today(conn, user_id) >= CONFIRMATIONS_PER_DAY:
        raise ChannelError(429, "at most 5 confirmation messages a day; try again tomorrow")
    secret = secrets.token_urlsafe(32) if channel == "mail" else f"{secrets.randbelow(10**6):06d}"
    valid = LINK_VALID if channel == "mail" else CODE_VALID
    conn.execute("UPDATE notify_channels SET code_hash = %s, code_expires_at = now() + %s, code_attempts = 0 "
                 "WHERE user_id = %s AND channel = %s", (hash_secret(secret), valid, str(user_id), channel))
    conn.execute("UPDATE notification_deliveries SET status = 'skipped', secret = NULL, error = 'replaced' "
                 "WHERE user_id = %s AND channel = %s AND kind = 'confirm' AND status = 'pending'",
                 (str(user_id), channel))
    conn.execute("INSERT INTO notification_deliveries (user_id, channel, kind, address, secret) "
                 "VALUES (%s, %s, 'confirm', %s, %s)", (str(user_id), channel, row["address"], secret))


def _verify(conn, user_id: str, channel: str, secret: str) -> dict:
    row = _row(conn, user_id, channel, lock=True)
    if row is None or row["verified_at"] is not None or not row["code_hash"]:
        raise ChannelError(409, "nothing waits for confirmation")
    if row["expired"] or row["code_attempts"] >= CODE_ATTEMPTS:
        raise ChannelError(410, "this confirmation has expired; request a new one")
    if not hmac.compare_digest(row["code_hash"], hash_secret(secret.strip())):
        conn.execute("UPDATE notify_channels SET code_attempts = code_attempts + 1 "
                     "WHERE user_id = %s AND channel = %s", (str(user_id), channel))
        raise ChannelError(400, "this confirmation does not match")
    conn.execute("UPDATE notify_channels SET verified_at = now(), active_since = now(), code_hash = NULL, "
                 "code_expires_at = NULL, code_attempts = 0 WHERE user_id = %s AND channel = %s",
                 (str(user_id), channel))
    return next(c for c in view(conn, user_id) if c["channel"] == channel)


def confirm_mail(conn, user_id: str, token: str) -> dict:
    """The confirmation link was opened by its signed-in owner."""
    return _verify(conn, user_id, "mail", token)


def verify_code(conn, user_id: str, code: str) -> dict:
    return _verify(conn, user_id, "rocketchat", code)
