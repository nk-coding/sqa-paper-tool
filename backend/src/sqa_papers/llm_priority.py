"""Interactive chat turns first: background model calls hold back while a turn streams.

The API process streams chat turns; the worker process runs ingest jobs (embeddings, figure
descriptions) and queued claim checks. Both reach the same llm-proxy, so a big ingest can make
a person wait for their answer. The two processes share only Postgres, so the signal lives there:

* a streaming turn holds a *shared* advisory lock (``LOCK_SPACE``, ``TURN_LOCK``) on a dedicated
  connection for its whole run (:func:`interactive_turn`). Postgres drops the lock when the turn
  ends or its process dies, so nothing needs a heartbeat or an expiry;
* background code calls :func:`yield_to_turns` before each model request. While any session of
  this database holds the lock it polls every ``POLL`` seconds, for at most
  ``LLM_BACKGROUND_MAX_WAIT`` seconds (default ``MAX_WAIT``), then proceeds anyway, so a stuck or
  very long turn never stalls ingest. Requests already running are not interrupted;
* once a request had to give up waiting, the background work of this process gets a pass of
  ``BURST`` seconds in which it does not wait. Its requests then run as one burst instead of one
  request every ``MAX_WAIT`` seconds, each wedged between chat requests: on a server that swaps
  models per request every such wedge costs two model switches (docs/develop/llm-calls.md).

Every database problem fails open: the turn runs without the lock, background calls do not wait.
"""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import psycopg

from . import db
from .config import settings

log = logging.getLogger(__name__)

LOCK_SPACE = 0x5351  # first key of the two-key advisory lock form: this application
TURN_LOCK = 1  # second key: "an interactive chat turn is streaming"
MAX_WAIT = 300.0  # seconds one background request waits at most (LLM_BACKGROUND_MAX_WAIT)
BURST = 60.0  # seconds without waiting after a request gave up waiting
POLL = 1.0
_pass_until: dict[int, float] = {}  # lock key → clock time until which background calls go at once

_HELD_SQL = """
SELECT EXISTS (
  SELECT 1 FROM pg_locks
  WHERE locktype = 'advisory' AND granted AND objsubid = 2
    AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
    AND classid::bigint = %s AND objid::bigint = %s
) AS held
"""


@contextmanager
def interactive_turn(key: int = TURN_LOCK) -> Iterator[None]:
    """Mark the enclosed block as a streaming interactive turn (for every process)."""
    conn = _hold(key)
    try:
        yield
    finally:
        if conn is not None:
            _release(conn, key)


def _release(conn: psycopg.Connection, key: int) -> None:
    """Unlock, then close. Closing alone ends the session too, but the server finishes that after
    ``close()`` has returned, so for a moment the lock would still be seen as held; the unlock is
    answered only once the lock is gone."""
    try:
        conn.execute("SELECT pg_advisory_unlock_shared(%s::int, %s::int)", (LOCK_SPACE, key))
    except Exception:  # noqa: BLE001 - closing the session releases it anyway
        log.debug("unlocking the turn lock failed", exc_info=True)
    try:
        conn.close()
    except Exception:  # noqa: BLE001
        log.debug("closing the turn lock connection failed", exc_info=True)


def _hold(key: int) -> psycopg.Connection | None:
    try:
        conn = psycopg.connect(settings.database_url, autocommit=True, connect_timeout=2,
                               application_name="sqa-papers interactive turn")
        conn.execute("SELECT pg_advisory_lock_shared(%s::int, %s::int)", (LOCK_SPACE, key))
        return conn
    except Exception:  # noqa: BLE001 - fail open: the turn runs, background work just won't yield
        log.warning("could not mark the chat turn as interactive", exc_info=True)
        return None


def turns_streaming(key: int = TURN_LOCK) -> bool:
    """True while any session of this database holds the turn lock."""
    with db.connection() as conn:
        return bool(conn.execute(_HELD_SQL, (LOCK_SPACE, key)).fetchone()["held"])


def _streaming(key: int) -> bool:
    try:
        return turns_streaming(key)
    except Exception:  # noqa: BLE001 - fail open
        log.debug("turn lock check failed", exc_info=True)
        return False


def background_max_wait() -> float:
    """``LLM_BACKGROUND_MAX_WAIT`` seconds, else ``MAX_WAIT``."""
    try:
        return max(0.0, float(os.environ.get("LLM_BACKGROUND_MAX_WAIT") or MAX_WAIT))
    except ValueError:
        return MAX_WAIT


def yield_to_turns(
    *,
    max_wait: float | None = None,
    poll: float = POLL,
    key: int = TURN_LOCK,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> float:
    """Wait while an interactive turn streams, at most ``max_wait`` s; returns the seconds waited."""
    cap = background_max_wait() if max_wait is None else max_wait
    start = clock()
    if start < _pass_until.get(key, float("-inf")):
        return 0.0
    while _streaming(key):
        waited = clock() - start
        if waited >= cap:
            log.info("background model calls proceed after waiting %.0f s for chat turns (burst of %.0f s)",
                     waited, BURST)
            _pass_until[key] = clock() + BURST
            return waited
        sleep(min(poll, cap - waited))
    return clock() - start
