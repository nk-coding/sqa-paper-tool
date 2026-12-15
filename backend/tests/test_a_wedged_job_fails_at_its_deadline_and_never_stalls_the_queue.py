"""Guard for the worker's recovery from a job that never returns (a lock wait, a hung volume): the worker
runs one job at a time, so such a job would stall every queue. A watchdog beside the job renews its
heartbeat (``locked_at``); past the kind's deadline it logs the stuck stack, fails the job (retried with
backoff) and ends the process, so the container restarts and Postgres drops the stuck session's locks.
Jobs whose worker stopped beating go back to the queue while the worker runs, not only at its start.
Every job logs that it finished and how long it took, with or without model calls. Pooled connections
end a transaction left idle, and the worker's lock waits fail after ``LOCK_TIMEOUT`` instead of hanging.
Kinds are the test's own, so jobs elsewhere in the database don't count."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

import logging
import threading
import time

import psycopg
import pytest
from db_fixtures import temp_db  # noqa: F401

from sqa_papers import db, jobs, worker
from sqa_papers.config import settings


@pytest.fixture
def fresh(temp_db, monkeypatch):
    monkeypatch.setattr(worker, "_GROUP", worker._ModelGroup())
    with db.connection() as conn:
        conn.execute("DELETE FROM jobs WHERE kind LIKE 't_wd_%'")


def _row(job_id: int) -> dict:
    with db.connection() as conn:
        return conn.execute("SELECT status, error, locked_at, run_after > now() AS backoff FROM jobs "
                            "WHERE id = %s", (job_id,)).fetchone()


def test_a_job_past_its_deadline_is_failed_with_its_stack_and_the_worker_exits(fresh, monkeypatch, caplog):
    release = threading.Event()
    exits: list[int] = []

    def stuck_in_a_lock_wait(payload):
        release.wait(10)

    jobs.handler("t_wd_stuck", deadline=0.3)(stuck_in_a_lock_wait)
    monkeypatch.setattr(worker, "_exit", lambda status: (exits.append(status), release.set()))
    job_id = jobs.enqueue("t_wd_stuck")
    with caplog.at_level(logging.INFO, logger="sqa_papers.worker"):
        assert worker.run_one(["t_wd_stuck"])
    assert exits == [worker.EXIT_DEADLINE]
    row = _row(job_id)
    assert row["status"] == "queued" and row["backoff"]  # attempt 1 of MAX_ATTEMPTS: retried later
    assert "passed its deadline of 0 s" in row["error"] and "stuck_in_a_lock_wait" in row["error"]
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "passed its deadline" in logged and "stuck_in_a_lock_wait" in logged
    assert "done after" not in logged  # the watchdog's verdict stands


def test_a_running_job_beats_its_heartbeat_and_only_silent_jobs_are_requeued(fresh, monkeypatch):
    monkeypatch.setattr(worker, "HEARTBEAT_SECONDS", 0.05)
    seen: list = []

    def slow(payload):
        seen.append(_row(payload["id"])["locked_at"])  # set by the claim
        time.sleep(0.4)
        seen.append(_row(payload["id"])["locked_at"])

    jobs.handler("t_wd_slow")(slow)
    job_id = jobs.enqueue("t_wd_slow")
    with db.connection() as conn:
        conn.execute("UPDATE jobs SET payload = jsonb_build_object('id', id) WHERE id = %s", (job_id,))
    assert worker.run_one(["t_wd_slow"])
    assert seen[1] > seen[0] and _row(job_id)["status"] == "done"

    silent = jobs.enqueue("t_wd_silent")
    beating = jobs.enqueue("t_wd_silent")
    with db.connection() as conn:
        conn.execute("UPDATE jobs SET status = 'running', locked_at = now() - %s WHERE id = %s",
                     (jobs.STALE_RUNNING * 2, silent))
        conn.execute("UPDATE jobs SET status = 'running', locked_at = now() WHERE id = %s", (beating,))
    monkeypatch.setattr(worker, "_next_requeue", 0.0)
    assert worker.requeue_due() >= 1
    assert worker.requeue_due() == 0  # not again before REQUEUE_SECONDS
    assert _row(silent)["status"] == "queued" and _row(beating)["status"] == "running"


def test_every_job_logs_its_end_and_duration_without_model_calls(fresh, caplog):
    jobs.handler("t_wd_quiet")(lambda payload: None)
    jobs.handler("t_wd_broken")(lambda payload: 1 / 0)
    jobs.enqueue("t_wd_quiet")
    jobs.enqueue("t_wd_broken")
    with caplog.at_level(logging.INFO, logger="sqa_papers.worker"):
        while worker.run_one(["t_wd_quiet", "t_wd_broken"]):
            pass
    logged = [r.getMessage() for r in caplog.records]
    assert any("(t_wd_quiet) done after" in m for m in logged)
    assert any("(t_wd_broken) failed: division by zero after" in m for m in logged)


def test_pooled_connections_end_idle_transactions_and_the_worker_lock_wait_fails_loudly(temp_db, monkeypatch):
    monkeypatch.setattr(db, "_session", dict(db._session))
    db.set_session(lock_timeout="200ms")
    with psycopg.connect(settings.database_url) as holder, psycopg.connect(settings.database_url) as waiter:
        db._configure(waiter)
        shown = waiter.execute("SHOW idle_in_transaction_session_timeout").fetchone()
        assert shown["idle_in_transaction_session_timeout"] == "10min"
        assert worker.LOCK_TIMEOUT == "2min"
        holder.execute("SELECT pg_advisory_xact_lock(4242)")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            waiter.execute("SELECT pg_advisory_xact_lock(4242)")
