"""Background model calls (worker) hold back while a chat turn streams (API process), at most
LLM_BACKGROUND_MAX_WAIT seconds per call, and go immediately when no turn streams. A call that gave up
waiting opens a burst: the next calls go at once for BURST seconds instead of each waiting the cap
again (one burst, not a model switch every cap). The turn's mark is a Postgres advisory lock, so it
works across processes; a fake clock keeps the test fast."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

import pytest
from db_fixtures import temp_db  # noqa: F401

from sqa_papers import llm_priority

KEY = 4711  # a lock of its own, so a turn elsewhere in the database cannot disturb the test


@pytest.fixture(autouse=True)
def _no_burst(monkeypatch):
    monkeypatch.delenv("LLM_BACKGROUND_MAX_WAIT", raising=False)
    llm_priority._pass_until.pop(KEY, None)
    yield
    llm_priority._pass_until.pop(KEY, None)


class FakeClock:
    def __init__(self, on_sleep=None):
        self.now, self.sleeps, self.on_sleep = 100.0, 0, on_sleep

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        self.sleeps += 1
        if self.on_sleep:
            self.on_sleep(self)


def _wait(clock: FakeClock) -> float:
    return llm_priority.yield_to_turns(key=KEY, clock=clock, sleep=clock.sleep)


def test_background_calls_proceed_immediately_when_no_turn_streams(temp_db):
    clock = FakeClock()
    assert _wait(clock) == 0 and clock.sleeps == 0


def test_background_calls_wait_while_a_turn_streams_and_proceed_after_the_cap(temp_db):
    clock = FakeClock()
    with llm_priority.interactive_turn(key=KEY):
        assert llm_priority.turns_streaming(KEY)
        waited = _wait(clock)
    assert waited == llm_priority.MAX_WAIT and clock.sleeps == llm_priority.MAX_WAIT / llm_priority.POLL
    assert not llm_priority.turns_streaming(KEY)  # the turn unlocked before it returned


def test_a_turn_releases_its_lock_before_it_returns(temp_db, monkeypatch):
    """The server ends a closed session only after ``close()`` returned, so closing alone left the lock
    visible for a moment (CI saw it held right after the turn): the turn unlocks before it closes. Kept
    open here, the session would hold the lock without that unlock."""
    import psycopg

    kept = []
    monkeypatch.setattr(psycopg.Connection, "close", lambda self: kept.append(self))
    with llm_priority.interactive_turn(key=KEY):
        assert llm_priority.turns_streaming(KEY)
    assert kept and not kept[0].closed
    try:
        assert not llm_priority.turns_streaming(KEY)
    finally:
        monkeypatch.undo()
        for conn in kept:
            conn.close()


def test_after_giving_up_background_calls_run_as_one_burst_then_wait_again(temp_db, monkeypatch):
    monkeypatch.setenv("LLM_BACKGROUND_MAX_WAIT", "5")
    clock = FakeClock()
    with llm_priority.interactive_turn(key=KEY):
        assert _wait(clock) == 5.0
        assert [_wait(clock) for _ in range(3)] == [0.0, 0.0, 0.0] and clock.sleeps == 5
        clock.now += llm_priority.BURST
        assert _wait(clock) == 5.0  # the burst is over: wait (at most the cap) again


def test_background_calls_resume_as_soon_as_the_turn_ends(temp_db):
    turn = llm_priority.interactive_turn(key=KEY)
    turn.__enter__()
    clock = FakeClock(on_sleep=lambda c: c.sleeps == 3 and turn.__exit__(None, None, None))
    assert _wait(clock) == 3.0


def test_a_chat_turn_marks_itself_interactive_for_its_whole_run(temp_db, monkeypatch):
    from sqa_papers.chat import engine

    seen = []
    monkeypatch.setattr(engine, "_turn", lambda *_a: seen.append(llm_priority.turns_streaming()))
    chat = {"id": "c-priority", "project_id": None, "owner_id": None}  # usage is attributed to both
    events = list(engine.run_turn_events(chat, "hello"))
    assert seen == [True] and not llm_priority.turns_streaming()
    assert events == []
