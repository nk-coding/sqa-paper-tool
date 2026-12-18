"""Job queue on the ``jobs`` table.

Producers call ``enqueue(kind, payload)``. Consumers register with ``@handler("kind")``;
a handler gets the payload dict and may return a JSON-able result stored on the row; a handler that
raises is requeued with backoff until ``MAX_ATTEMPTS``, and may ask ``last_attempt()`` whether a failure
now would be final (e.g. to retry a transient outage, but degrade on the last attempt).
The worker (``sqa_papers.worker``) claims rows with ``FOR UPDATE SKIP LOCKED``.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta
from typing import Any

from psycopg.types.json import Jsonb

from . import db

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (10, 60, 300)
# A running job's worker renews ``locked_at`` every minute (``heartbeat``); a row older than this lost
# its worker. 30 min, not less: the API also records an inline claim verification as a ``running``
# row (``access/verify.py``) without a heartbeat.
STALE_RUNNING = timedelta(minutes=30)
DEFAULT_DEADLINE = 3600.0  # seconds a job may run before the worker gives up on it (``handler``)

Handler = Callable[[dict[str, Any]], Any]
_handlers: dict[str, Handler] = {}
_roles: dict[str, str] = {}
_deadlines: dict[str, float] = {}
# Model role → the setting naming its model; jobs whose roles name the same model form one group.
_ROLE_SETTING = {"chat": "llm_model", "embed": "embed_model", "vision": "llm_vision_model"}


def handler(kind: str, model: str | None = None,
            deadline: float | None = None) -> Callable[[Handler], Handler]:
    """Register ``fn`` as the handler of jobs of ``kind``; ``model`` is the role (``chat``, ``embed``,
    ``vision``) of the llm-proxy model the job mostly calls, used to group jobs by model; ``deadline``
    the seconds a job may run (default ``DEFAULT_DEADLINE``) before the worker fails it and restarts."""

    def register(fn: Handler) -> Handler:
        _handlers[kind] = fn
        if model:
            _roles[kind] = model
        if deadline:
            _deadlines[kind] = deadline
        return fn

    return register


def handlers() -> dict[str, Handler]:
    return dict(_handlers)


def deadline_of(kind: str) -> float:
    return _deadlines.get(kind, DEFAULT_DEADLINE)


_attempt: ContextVar[int | None] = ContextVar("job_attempt", default=None)
_running: ContextVar[int | None] = ContextVar("job_running", default=None)


@contextmanager
def attempt(number: int, job_id: int | None = None) -> Iterator[None]:
    """While the worker runs a job: the attempt it is on (1-based), for ``last_attempt``, and the job's
    id, for ``progress``."""
    token, running = _attempt.set(number), _running.set(job_id)
    try:
        yield
    finally:
        _attempt.reset(token)
        _running.reset(running)


def current() -> int | None:
    """The id of the job the worker runs in this context (None outside a worker job)."""
    return _running.get()


def progress(data: dict[str, Any]) -> None:
    """Report how far the running job got: stored as its ``result`` while it runs (``complete``
    replaces it with the real result). Outside a worker job nothing happens."""
    job_id = _running.get()
    if job_id is None:
        return
    with db.connection() as conn:
        conn.execute("UPDATE jobs SET result = %s WHERE id = %s AND status = 'running'",
                      (Jsonb(json.loads(json.dumps(data, default=str))), job_id))


def last_attempt() -> bool:
    """Whether a failure of the running job is final (``fail`` will not requeue it); True outside a
    worker job, where nothing retries."""
    number = _attempt.get()
    return number is None or number >= MAX_ATTEMPTS


def model_of(kind: str) -> str | None:
    """The model a job of ``kind`` mostly calls (``None``: no model, or the role is not configured)."""
    from .config import settings

    role = _roles.get(kind)
    return (getattr(settings, _ROLE_SETTING[role], None) or None) if role else None


def other_model_kinds(kinds: list[str], model: str | None) -> list[str]:
    """Kinds among ``kinds`` whose jobs would make the server switch away from ``model``."""
    if not model:
        return []
    return [k for k in kinds if model_of(k) not in (None, model)]


def enqueue(kind: str, payload: dict[str, Any] | None = None, run_after: datetime | None = None,
            conn=None) -> int:
    """Queue a job; pass ``conn`` to enqueue inside the caller's transaction."""
    sql = (
        "INSERT INTO jobs (kind, payload, run_after) VALUES (%s, %s, coalesce(%s, now())) RETURNING id"
    )
    params = (kind, Jsonb(payload or {}), run_after)
    if conn is not None:
        return conn.execute(sql, params).fetchone()["id"]
    with db.connection() as c:
        return c.execute(sql, params).fetchone()["id"]


def get(job_id: int) -> dict | None:
    with db.connection() as conn:
        return conn.execute(
            "SELECT id, kind, payload, status, attempts, error, result, created_at, finished_at"
            " FROM jobs WHERE id = %s",
            (job_id,),
        ).fetchone()


def claim(kinds: list[str], defer: list[str] | None = None) -> dict | None:
    """Take the next runnable job of one of ``kinds`` and mark it running. Jobs of the ``defer`` kinds
    go after every other due job (the worker defers jobs that would switch the model, see
    ``worker.run_one``); otherwise the oldest goes first."""
    with db.connection() as conn:
        row = conn.execute(
            "SELECT id, kind, payload, attempts FROM jobs"
            " WHERE status = 'queued' AND run_after <= now() AND kind = ANY(%s)"
            " ORDER BY kind = ANY(%s), run_after, id FOR UPDATE SKIP LOCKED LIMIT 1",
            (kinds, list(defer or [])),
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE jobs SET status = 'running', locked_at = now(), attempts = attempts + 1 WHERE id = %s",
            (row["id"],),
        )
        row["attempts"] += 1
        return row


def complete(job_id: int, result: Any) -> None:
    value = None if result is None else Jsonb(json.loads(json.dumps(result, default=str)))
    with db.connection() as conn:
        conn.execute(
            "UPDATE jobs SET status = 'done', result = %s, error = NULL, finished_at = now(),"
            " locked_at = NULL WHERE id = %s",
            (value, job_id),
        )


def fail(job_id: int, attempts: int, error: str) -> None:
    """Requeue with backoff, or mark failed after ``MAX_ATTEMPTS``."""
    with db.connection() as conn:
        if attempts >= MAX_ATTEMPTS:
            conn.execute(
                "UPDATE jobs SET status = 'failed', error = %s, finished_at = now(), locked_at = NULL"
                " WHERE id = %s",
                (error[:4000], job_id),
            )
            return
        delay = BACKOFF_SECONDS[min(attempts - 1, len(BACKOFF_SECONDS) - 1)]
        conn.execute(
            "UPDATE jobs SET status = 'queued', error = %s, locked_at = NULL,"
            " run_after = now() + make_interval(secs => %s) WHERE id = %s",
            (error[:4000], delay, job_id),
        )


def heartbeat(job_id: int) -> None:
    """The worker still runs the job: renew its ``locked_at`` so ``requeue_stale`` leaves it alone."""
    with db.connection() as conn:
        conn.execute("UPDATE jobs SET locked_at = now() WHERE id = %s AND status = 'running'", (job_id,))


def requeue_stale() -> int:
    """Jobs left 'running' by a worker that stopped beating (crashed, killed) go back to the queue."""
    with db.connection() as conn:
        cur = conn.execute(
            "UPDATE jobs SET status = 'queued', locked_at = NULL"
            " WHERE status = 'running' AND locked_at < now() - %s",
            (STALE_RUNNING,),
        )
        return cur.rowcount
