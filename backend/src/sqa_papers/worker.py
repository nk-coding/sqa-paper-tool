"""Background worker: imports the handler modules, then claims and runs jobs until stopped."""

from __future__ import annotations

import importlib
import logging
import os
import signal
import sys
import threading
import time
import traceback

from . import db, housekeeping, jobs, llm_trace, llm_usage
from .notify import delivery

log = logging.getLogger(__name__)

HANDLER_MODULES = (
    "sqa_papers.ingest.handlers",
    "sqa_papers.metadata",
    "sqa_papers.access.verify",
    "sqa_papers.access.ask",
    "sqa_papers.gitrepo.worker_hook",
    "sqa_papers.builds.worker_hook",
    "sqa_papers.writing.check_worker",
    "sqa_papers.sources.web",
    "sqa_papers.ingest.backfill",
    "sqa_papers.ingest.citations",
    "sqa_papers.projects.archive.service",
    "sqa_papers.projects.deletion",
    "sqa_papers.writing.cited_quotes",
)
IDLE_SECONDS = 2.0
MAX_STREAK = 20  # jobs of one model in a row before a job of another model may go first again
HEARTBEAT_SECONDS = 60.0  # the running job's locked_at is renewed this often (jobs.heartbeat)
REQUEUE_SECONDS = 60.0  # how often the loop puts jobs of dead workers back (jobs.requeue_stale)
NOTIFY_SECONDS = 60.0  # how often the notification delivery sweep runs (notify/delivery.py)
# A lock wait of the worker fails after this instead of hanging forever. Long enough for the waits
# the worker means to make (a git snapshot behind a push, an automatic build behind a compile).
LOCK_TIMEOUT = "2min"
EXIT_DEADLINE = 70  # exit status when a job passed its deadline: the container restarts the worker


class _ModelGroup:
    """The model the last jobs used and how many in a row: jobs of other models wait behind the
    due jobs of this one (at most ``MAX_STREAK`` in a row), so a server that swaps models per request
    sees runs of one model instead of embedding, vision, chat, embedding, …
    (docs/develop/llm-calls.md)."""

    def __init__(self) -> None:
        self.model: str | None = None
        self.streak = 0

    def defer(self, kinds: list[str]) -> list[str]:
        return [] if self.streak >= MAX_STREAK else jobs.other_model_kinds(kinds, self.model)

    def ran(self, kind: str) -> None:
        model = jobs.model_of(kind)
        if model is None:  # jobs without a model call keep the group
            return
        self.streak = self.streak + 1 if model == self.model else 1
        self.model = model


_GROUP = _ModelGroup()


def load_handlers() -> list[str]:
    """Import every handler module that exists; returns the job kinds now registered."""
    for name in HANDLER_MODULES:
        try:
            importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name and name.startswith(exc.name):
                log.info("handler module %s not present, skipped", name)
            else:
                raise
    return sorted(jobs.handlers())


class _Watchdog:
    """Beside a running job: renews its heartbeat and, once the job passes its deadline, logs where it
    is stuck, fails it and ends the process. A thread blocked in a lock wait or on a hung volume cannot
    be interrupted, and a worker runs one job at a time, so a wedged job would stall every queue;
    exiting closes its database session (Postgres releases its locks) and the container restarts."""

    def __init__(self, job: dict, deadline: float) -> None:
        self.job, self.deadline, self.expired = job, deadline, False
        self._owner = threading.get_ident()
        self._done = threading.Event()
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._watch, name=f"watchdog-{job['id']}", daemon=True)

    def __enter__(self) -> _Watchdog:
        self._start = time.monotonic()
        self._thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        with self._lock:  # an expiry in progress finishes first (and ends the process)
            self._done.set()
        self._thread.join()

    def _watch(self) -> None:
        while True:
            left = self.deadline - (time.monotonic() - self._start)
            if self._done.wait(max(0.0, min(HEARTBEAT_SECONDS, left))):
                return
            if left <= HEARTBEAT_SECONDS:
                with self._lock:
                    if not self._done.is_set():
                        self._expire()
                return
            try:
                jobs.heartbeat(self.job["id"])
            except Exception:  # noqa: BLE001 - a missed beat only risks an early requeue
                log.warning("heartbeat of job %s failed", self.job["id"], exc_info=True)

    def _expire(self) -> None:
        self.expired = True
        frame = sys._current_frames().get(self._owner)
        stack = "".join(traceback.format_stack(frame)) if frame else "(stack unavailable)"
        job = self.job
        log.error("job %s (%s) passed its deadline of %.0f s; the worker restarts. Stuck at:\n%s",
                  job["id"], job["kind"], self.deadline, stack)
        try:
            jobs.fail(job["id"], job["attempts"], f"passed its deadline of {self.deadline:.0f} s; stuck at:\n"
                      + stack[-3500:])
        except Exception:  # noqa: BLE001 - the restart puts it back anyway (requeue_stale)
            log.exception("could not record the deadline of job %s", job["id"])
        for handler in logging.getLogger().handlers:
            handler.flush()
        _exit(EXIT_DEADLINE)


def _exit(status: int) -> None:
    os._exit(status)  # sys.exit would end only the watchdog thread


def run_one(kinds: list[str]) -> bool:
    """Run one job if any is due; returns whether a job ran."""
    job = jobs.claim(kinds, defer=_GROUP.defer(kinds))
    if job is None:
        return False
    fn = jobs.handlers()[job["kind"]]
    log.info("job %s (%s) attempt %s", job["id"], job["kind"], job["attempts"])
    _GROUP.ran(job["kind"])
    start = time.monotonic()
    error: Exception | None = None
    trace = ""
    with (_Watchdog(job, jobs.deadline_of(job["kind"])) as dog, llm_trace.tally() as used,
          llm_usage.for_job(job["kind"], job["payload"] or {}), jobs.attempt(job["attempts"], job["id"])):
        try:
            result = fn(job["payload"] or {})
        except Exception as exc:  # noqa: BLE001 - every failure is recorded on the job row
            error, trace = exc, traceback.format_exc(limit=5)
    if dog.expired:  # the watchdog failed the job already
        return True
    if error is not None:
        jobs.fail(job["id"], job["attempts"], f"{error}\n{trace}")
    else:
        jobs.complete(job["id"], result)
    calls = f"; {used.summary()}" if used.calls else ""
    log.log(logging.WARNING if error else logging.INFO, "job %s (%s) %s after %.1f s%s",
            job["id"], job["kind"], f"failed: {error}" if error else "done", time.monotonic() - start, calls)
    return True


_next_requeue = 0.0


def requeue_due(clock=time.monotonic) -> int:
    """Every ``REQUEUE_SECONDS``: jobs whose worker stopped beating go back to the queue."""
    global _next_requeue
    if clock() < _next_requeue:
        return 0
    _next_requeue = clock() + REQUEUE_SECONDS
    count = jobs.requeue_stale()
    if count:
        log.warning("requeued %s jobs whose worker stopped", count)
    return count


_next_notify = 0.0


def deliver_due(clock=time.monotonic) -> dict | None:
    """Every ``NOTIFY_SECONDS``: queue the notification bundles that are due and send what is pending."""
    global _next_notify
    if clock() < _next_notify:
        return None
    _next_notify = clock() + NOTIFY_SECONDS
    done = delivery.sweep()
    if done["planned"] or done["handled"]:
        log.info("notifications: %s bundles queued, %s deliveries handled", done["planned"], done["handled"])
    return done


def run(stop: threading.Event | None = None) -> None:
    stop = stop or threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, lambda *_: stop.set())
        except ValueError:  # not the main thread
            pass
    db.set_session(lock_timeout=LOCK_TIMEOUT)  # before the pool opens its connections
    kinds = load_handlers()
    if not kinds:
        log.warning("no job handlers registered; worker idles")
    log.info("worker started for kinds: %s", ", ".join(kinds) or "-")
    while not stop.is_set():
        housekeeping.run_due()  # hourly: expired sessions, blob and repository garbage collection
        try:
            requeue_due()
            deliver_due()
            ran = bool(kinds) and run_one(kinds)
        except Exception:  # noqa: BLE001 - DB hiccups must not kill the worker
            log.exception("worker loop error")
            ran = False
        if not ran:
            stop.wait(IDLE_SECONDS)
