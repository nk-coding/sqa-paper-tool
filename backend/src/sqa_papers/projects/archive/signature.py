"""The archive's signature (ADR 8 §1, §5): HMAC-SHA256 over the SHA-256 of every entry, keyed with a key
derived from ``SECRET_PEPPER``. It verifies only on an instance with the same pepper, which is how an
import knows that this instance exported the archive and nobody changed it since."""

from __future__ import annotations

import hashlib
import hmac

from ...config import settings

FORMAT = "sqa-project-archive"
VERSION = 1
ENTRY = "signature"


def _key() -> bytes:
    return hmac.new(settings.secret_pepper.encode(), FORMAT.encode(), hashlib.sha256).digest()


def _message(hashes: dict[str, str]) -> bytes:
    return "".join(f"{name} {sha}\n" for name, sha in sorted(hashes.items()) if name != ENTRY).encode()


def sign(hashes: dict[str, str]) -> str:
    """Signature over ``entry name → sha256 hex`` of every other entry (the manifest included)."""
    return hmac.new(_key(), _message(hashes), hashlib.sha256).hexdigest()


def verify(hashes: dict[str, str], signature: str | None) -> bool:
    return bool(signature) and hmac.compare_digest(sign(hashes), signature.strip())


def instance_id(conn) -> str | None:
    row = conn.execute("SELECT id FROM instance_identity").fetchone()
    return str(row["id"]) if row else None
