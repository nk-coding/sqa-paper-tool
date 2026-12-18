"""The signed one-click unsubscribe link of notification mails (ADR 6 §8, RFC 8058).

The token names a person and a channel and carries an HMAC (``SECRET_PEPPER``) over both, so it can
only be made by the server; using it sets that one channel's cadence to *off* and does nothing else.
It is the only ``public`` route of notifications (``api/routes/notify_unsubscribe.py``): a mail client
may call it without a session.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
from uuid import UUID

from .. import config
from .channels import CHANNELS

_PURPOSE = b"sqa-papers notification unsubscribe"


def _sig(user_id: str, channel: str) -> str:
    key = hmac.new(config.settings.secret_pepper.encode(), _PURPOSE, hashlib.sha256).digest()
    mac = hmac.new(key, f"{user_id}:{channel}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac[:24]).decode().rstrip("=")


def token(user_id: str, channel: str) -> str:
    return f"{user_id}.{channel}.{_sig(str(user_id), channel)}"


def parse(value: str) -> tuple[str, str] | None:
    """``(user id, channel)`` of a genuine token, None otherwise."""
    parts = (value or "").split(".")
    if len(parts) != 3 or parts[1] not in CHANNELS:
        return None
    try:
        user_id = str(UUID(parts[0]))
    except ValueError:
        return None
    return (user_id, parts[1]) if hmac.compare_digest(parts[2], _sig(user_id, parts[1])) else None


def url(user_id: str, channel: str) -> str:
    return f"{config.settings.public_base_url.rstrip('/')}/api/notify/unsubscribe?t={token(user_id, channel)}"


def apply(conn, value: str) -> bool:
    """Switch the token's channel off; False for a token that is not genuine."""
    found = parse(value)
    if found is None:
        return False
    conn.execute("UPDATE notify_channels SET cadence = 'off' WHERE user_id = %s AND channel = %s", found)
    return True
