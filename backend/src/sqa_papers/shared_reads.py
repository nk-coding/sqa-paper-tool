"""One expensive read for every request that asks for it at the same database state.

Opening the claims page sends ``claims``, ``verify`` and ``validation-groups`` at once; each needs the
whole claims list, and in one Python process they would only compete for the interpreter. The state is
PostgreSQL's own snapshot (``pg_current_snapshot()``): two transactions with the same one see the same
rows, and the next committed write, whatever it touches, makes a new one. So nothing is invalidated by
hand and nothing older than the asking transaction is ever returned.

Not for a transaction that has written: it sees rows others do not, under a snapshot they may share.
"""

from __future__ import annotations

import pickle
import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable

import psycopg

_KEEP = 32
_WAIT_S = 10.0  # for a request computing the same; then compute it too (it may wait for a lock we hold)
_results: OrderedDict[tuple, bytes] = OrderedDict()
_computing: dict[tuple, threading.Lock] = {}
_guard = threading.Lock()

_STATE = ("SELECT pg_current_snapshot()::text AS snapshot, "
          "pg_current_xact_id_if_assigned() IS NOT NULL AS wrote")


def _state(conn: psycopg.Connection) -> str | None:
    row = conn.execute(_STATE).fetchone()
    return None if row["wrote"] else row["snapshot"]


def _kept(key: tuple) -> bytes | None:
    with _guard:
        if key in _results:
            _results.move_to_end(key)
        return _results.get(key)


def read[T](conn: psycopg.Connection, key: tuple[Hashable, ...], compute: Callable[[], T]) -> T:
    """``compute()``, or its result for ``key`` at this database state. ``key`` names the read and every
    argument that shapes it (the caller's view included). Each caller gets a copy of its own."""
    snapshot = _state(conn)
    if snapshot is None:
        return compute()
    full = (conn.info.host, conn.info.port, conn.info.dbname, snapshot, *key)
    if (kept := _kept(full)) is not None:
        return pickle.loads(kept)  # noqa: S301 - our own bytes, never left this process
    with _guard:
        lock = _computing.setdefault(full, threading.Lock())
    held = lock.acquire(timeout=_WAIT_S)
    try:
        if (kept := _kept(full)) is not None:
            return pickle.loads(kept)  # noqa: S301
        result = compute()
        if _state(conn) is not None:  # computing wrote nothing (a read may refresh a stored anchor)
            with _guard:
                _results[full] = pickle.dumps(result, pickle.HIGHEST_PROTOCOL)
                while len(_results) > _KEEP:
                    _results.popitem(last=False)
        return result
    finally:
        if held:
            lock.release()
        with _guard:
            _computing.pop(full, None)
