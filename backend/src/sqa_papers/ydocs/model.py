"""Who caused a document update (stored on every ``ydoc_updates`` row)."""

from __future__ import annotations

from dataclasses import dataclass

ORIGINS = ("user", "guest", "agent", "token", "git", "system")


@dataclass(frozen=True)
class Actor:
    origin: str  # 'user'|'guest'|'agent'|'token'|'git'|'system'
    user_id: str | None = None
    token_id: str | None = None
    share_link_id: str | None = None

    def __post_init__(self) -> None:
        if self.origin not in ORIGINS:
            raise ValueError(f"unknown actor origin {self.origin!r}")


SYSTEM = Actor("system")
