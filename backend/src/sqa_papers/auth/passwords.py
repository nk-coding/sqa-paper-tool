"""argon2id password hashing with a server-side pepper (HMAC of the password before hashing)."""

from __future__ import annotations

import hashlib
import hmac

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from ..config import settings

_hasher = PasswordHasher()
MIN_LENGTH = 8


def _peppered(password: str) -> str:
    return hmac.new(settings.secret_pepper.encode(), password.encode(), hashlib.sha256).hexdigest()


def hash_password(password: str) -> str:
    return _hasher.hash(_peppered(password))


_DUMMY_HASH: str | None = None


def burn_verify(password: str) -> None:
    """Spend the same argon2 time as a real check (unknown user), so timing reveals nothing."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("sqa-dummy-password-for-timing")
    verify_password(_DUMMY_HASH, password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, _peppered(password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def check_strength(password: str) -> str | None:
    """An error message, or None when the password is acceptable."""
    if len(password) < MIN_LENGTH:
        return f"password must have at least {MIN_LENGTH} characters"
    return None
