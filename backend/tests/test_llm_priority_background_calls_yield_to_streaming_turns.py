"""Background model calls (worker) hold back while a chat turn streams (API process), at most
MAX_WAIT seconds per call, and go immediately when no turn streams. The turn's mark is a Postgres
advisory lock, so it works across processes; a fake clock keeps the test fast."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

from db_fixtures import temp_db  # noqa: F401

from sqa_papers import llm_priority

KEY = 4711  # a lock of its own, so a turn elsewhere in the database cannot disturb the test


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
    assert not llm_priority.turns_streaming(KEY)  # the lock went with the turn's connection


def test_background_calls_resume_as_soon_as_the_turn_ends(temp_db):
    turn = llm_priority.interactive_turn(key=KEY)
    turn.__enter__()
    clock = FakeClock(on_sleep=lambda c: c.sleeps == 3 and turn.__exit__(None, None, None))
    assert _wait(clock) == 3.0


def test_a_chat_turn_marks_itself_interactive_for_its_whole_run(temp_db, monkeypatch):
    from sqa_papers.chat import engine

    seen = []
    monkeypatch.setattr(engine, "_turn", lambda *_a: seen.append(llm_priority.turns_streaming()))
    events = list(engine.run_turn_events({"id": "c-priority"}, "hello"))
    assert seen == [True] and not llm_priority.turns_streaming()
    assert events == []
