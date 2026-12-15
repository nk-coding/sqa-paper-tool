"""Background worker: imports the handler modules, then claims and runs jobs until stopped."""

from __future__ import annotations

import importlib
import logging
import signal
import threading
import traceback

from . import housekeeping, jobs, llm_trace, llm_usage

log = logging.getLogger(__name__)

HANDLER_MODULES = (
    "sqa_papers.ingest.handlers",
    "sqa_papers.metadata",
    "sqa_papers.access.verify",
    "sqa_papers.gitrepo.worker_hook",
    "sqa_papers.builds.worker_hook",
    "sqa_papers.writing.check_worker",
    "sqa_papers.sources.web",
)
IDLE_SECONDS = 2.0
MAX_STREAK = 20  # jobs of one model in a row before a job of another model may go first again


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


def run_one(kinds: list[str]) -> bool:
    """Run one job if any is due; returns whether a job ran."""
    job = jobs.claim(kinds, defer=_GROUP.defer(kinds))
    if job is None:
        return False
    fn = jobs.handlers()[job["kind"]]
    log.info("job %s (%s) attempt %s", job["id"], job["kind"], job["attempts"])
    _GROUP.ran(job["kind"])
    with llm_trace.tally() as used, llm_usage.for_job(job["kind"], job["payload"] or {}):
        try:
            result = fn(job["payload"] or {})
        except Exception as exc:  # noqa: BLE001 - every failure is recorded on the job row
            log.warning("job %s failed: %s", job["id"], exc)
            jobs.fail(job["id"], job["attempts"], f"{exc}\n{traceback.format_exc(limit=5)}")
        else:
            jobs.complete(job["id"], result)
    if used.calls:
        log.info("job %s (%s): %s", job["id"], job["kind"], used.summary())
    return True


def run(stop: threading.Event | None = None) -> None:
    stop = stop or threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, lambda *_: stop.set())
        except ValueError:  # not the main thread
            pass
    kinds = load_handlers()
    if not kinds:
        log.warning("no job handlers registered; worker idles")
    log.info("worker started for kinds: %s", ", ".join(kinds) or "-")
    jobs.requeue_stale()
    while not stop.is_set():
        housekeeping.run_due()  # hourly: expired sessions, blob and repository garbage collection
        try:
            ran = bool(kinds) and run_one(kinds)
        except Exception:  # noqa: BLE001 - DB hiccups must not kill the worker
            log.exception("worker loop error")
            ran = False
        if not ran:
            stop.wait(IDLE_SECONDS)
