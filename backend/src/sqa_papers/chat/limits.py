"""What a chat turn may ask for (ADR 3 §12 "Chat"): the model comes from an allow-list, and each user
has a number of turns per hour and of turns running at once, counted in the database
(:mod:`sqa_papers.hourly_limits`) so all backend processes share them. Beyond either limit a turn is
refused with 429 ``chat_turn_limit`` before it starts."""

from __future__ import annotations

from collections.abc import Iterator

from .. import db, hourly_limits
from ..config import settings

TURN_LIMIT_CODE = "chat_turn_limit"
HOUR = 3600
RUNNING_LEASE_SECONDS = 15 * 60  # a running turn's slot expires after this even if never released


def allowed_models() -> tuple[str, ...]:
    """``LLM_MODEL`` and the ``LLM_CHAT_MODELS`` the deployment lists; nothing else."""
    return tuple(dict.fromkeys((settings.llm_model, *settings.chat_models)))


def model_allowed(name: str | None) -> bool:
    return not name or name in allowed_models()


def admit_turn(user_id: str) -> int:
    """Count a new turn of ``user_id`` and take one of their running slots; raises ``AccessError`` (429
    ``chat_turn_limit``) when the hourly or the concurrent limit is reached (then nothing is counted).
    Returns the running slot, to be released when the turn ends (:func:`release_turn`)."""
    with db.connection() as conn:
        hourly_limits.take(
            conn, "chat_turn", str(user_id), settings.chat_turns_per_hour, window=HOUR, code=TURN_LIMIT_CODE,
            detail=f"At most {settings.chat_turns_per_hour} chat turns per hour; try again later.")
        return hourly_limits.take(
            conn, "chat_running", str(user_id), settings.chat_concurrent_turns, window=RUNNING_LEASE_SECONDS,
            code=TURN_LIMIT_CODE,
            detail=f"At most {settings.chat_concurrent_turns} chat turns at once; wait for one to finish.")


def release_turn(slot: int) -> None:
    with db.connection() as conn:
        hourly_limits.release(conn, slot)


def holding_slot(events: Iterator[dict], slot: int) -> Iterator[dict]:
    """``events`` of a turn; the running slot is freed when the stream ends (also when the client goes
    away, which stops the turn)."""
    try:
        yield from events
    finally:
        release_turn(slot)
