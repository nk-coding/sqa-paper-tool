"""Model work an agent's call waits for, kept on a ``jobs`` row so a slow run is not lost.

:func:`run` does the work in a thread and waits up to ``VERIFY_WAIT_SECONDS``: a finished run is the
answer, a slower one goes on and is read later by its ``job_id`` (:func:`state`), a failed one says so.
The row belongs to the user who asked: ids are sequential, so another user's job looks ``unknown``.
Used by ``verify_claim`` (:mod:`.verify`) and ``ask_paper`` (:mod:`.ask`)."""

from __future__ import annotations

import contextvars
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from psycopg.types.json import Jsonb

from .. import db, jobs
from ..config import settings
from .common import jsonable

log = logging.getLogger(__name__)


def _start(kind: str, payload: dict) -> int:
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO jobs (kind, payload, status, attempts, locked_at) "
            "VALUES (%s, %s, 'running', 1, now()) RETURNING id",
            (kind, Jsonb(payload)),
        ).fetchone()["id"]


def _run_and_store(job_id: int, kind: str, work: Callable[[], dict]) -> dict:
    try:
        result = work()
    except Exception as exc:  # noqa: BLE001 - recorded on the job row
        log.exception("%s job %s failed", kind, job_id)
        jobs.fail(job_id, jobs.MAX_ATTEMPTS, f"{type(exc).__name__}: {exc}")
        raise
    jobs.complete(job_id, result)
    return result


def run(pool: ThreadPoolExecutor, kind: str, payload: dict, work: Callable[[], dict], *, slow: str,
        failed: str, wait: float | None = None) -> dict:
    """``work()``'s result with its ``job_id`` if ready within ``wait`` seconds, else ``{job_id, status:
    "running", hint: slow}``, or ``{job_id, status: "failed", error, hint: failed}``; never nothing.
    The thread keeps the caller's context, so its model calls are attributed to the caller's project."""
    job_id = _start(kind, payload)
    future = pool.submit(contextvars.copy_context().run, _run_and_store, job_id, kind, work)
    try:
        return {**future.result(timeout=settings.verify_wait_seconds if wait is None else wait),
                "job_id": job_id}
    except FutureTimeout:
        return {"job_id": job_id, "status": "running", "hint": slow}
    except Exception as exc:  # noqa: BLE001 - the model server failed: say so, in the documented shape
        return {"job_id": job_id, "status": "failed", "error": f"{type(exc).__name__}: {exc}"[:300],
                "hint": failed}


def state(kind: str, job_id: int, paper_visible: Callable[[str | None], bool], user_id: str | None) -> dict:
    """State of a ``kind`` job of ``user_id`` (its result, ``status: done`` and ``paper_id`` once it is
    done); ``paper_visible(paper_id)`` re-checks access. Jobs of others and without owner: ``unknown``."""
    row = jobs.get(job_id)
    payload = (row or {}).get("payload") or {}
    if (not row or row["kind"] != kind or not user_id
            or str(payload.get("user_id") or "") != str(user_id)
            or not paper_visible(payload.get("paper_id"))):
        return {"job_id": job_id, "status": "unknown"}
    if row["status"] == "done":
        return {"status": "done", **(row["result"] or {}), "job_id": job_id,
                "paper_id": payload.get("paper_id")}
    return jsonable({"job_id": job_id, "status": row["status"], "error": row["error"]})
