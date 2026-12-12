"""Imported by the worker (``sqa_papers.worker.HANDLER_MODULES``): registers the ``claim_check`` job
(``link_check``) and starts the sweeper thread that queues it, debounced.

A project is due when its claims changed (``claims_changed_at``: evidence linked or removed, a claim
created, re-attached or deleted, agent sentences recorded) or its text changed (``updated_at``, set
by every document update) after the last sweep, and nothing changed for ``DEBOUNCE`` seconds (or
the last sweep is ``MAX_DELAY`` seconds old, so steady typing still gets checks now and then). The
claim of a due project sets ``claims_checked_at`` in one ``UPDATE … FOR UPDATE SKIP LOCKED``, so
several workers never take it twice. The job calls the model only for claims whose fingerprint
differs from the one their last check judged.
"""

from __future__ import annotations

import logging
import threading

from . import link_check

log = logging.getLogger(__name__)

POLL = 3.0


def _loop(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            link_check.sweep_once()
        except Exception:  # noqa: BLE001 - the sweeper must survive DB hiccups
            log.exception("claim check sweep failed")
        stop.wait(POLL)


_started: list[threading.Thread] = []


def start(stop: threading.Event | None = None) -> threading.Thread:
    if not _started or not _started[0].is_alive():
        thread = threading.Thread(target=_loop, args=(stop or threading.Event(),), name="claim-check-sweeper",
                                  daemon=True)
        thread.start()
        _started[:] = [thread]
    return _started[0]


start()
