"""Interactive chat turns first: background model calls hold back while a turn streams.

The API process streams chat turns; the worker process runs ingest jobs (embeddings, figure
descriptions) and queued claim checks. Both reach the same llm-proxy, so a big ingest can make
a person wait for their answer. The two processes share only Postgres, so the signal lives there:

* a streaming turn holds a *shared* advisory lock (``LOCK_SPACE``, ``TURN_LOCK``) on a dedicated
  connection for its whole run (:func:`interactive_turn`). Postgres drops the lock when the turn
  ends or its process dies, so nothing needs a heartbeat or an expiry;
* background code calls :func:`yield_to_turns` before each model request. While any session of
  this database holds the lock it polls every ``POLL`` seconds, for at most ``MAX_WAIT`` seconds
  per request, then proceeds anyway, so a stuck or very long turn never stalls ingest. Requests
  already running are not interrupted.

Every database problem fails open: the turn runs without the lock, background calls do not wait.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import psycopg

from . import db
from .config import settings

log = logging.getLogger(__name__)

LOCK_SPACE = 0x5351  # first key of the two-key advisory lock form: this application
TURN_LOCK = 1  # second key: "an interactive chat turn is streaming"
MAX_WAIT = 20.0  # seconds one background request waits at most
POLL = 1.0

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
            try:
                conn.close()  # ends the session, which releases the lock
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


def yield_to_turns(
    *,
    max_wait: float = MAX_WAIT,
    poll: float = POLL,
    key: int = TURN_LOCK,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> float:
    """Wait while an interactive turn streams, at most ``max_wait`` s; returns the seconds waited."""
    start = clock()
    while _streaming(key):
        waited = clock() - start
        if waited >= max_wait:
            log.info("background model call proceeds after waiting %.0f s for chat turns", waited)
            return waited
        sleep(min(poll, max_wait - waited))
    return clock() - start
