"""Sliding-window limits kept in the database (``rate_events``), so every backend process shares them
(the in-memory ``auth.ratelimit`` is per process). :func:`take` checks and counts in one step under an
advisory lock on the key: parallel requests, in one process or many, cannot both take the last slot.

A slot can also be a lease: :func:`release` frees it early (a running chat turn that ended); a lease
that is never released expires with its window (a crashed process)."""

from __future__ import annotations

from .access.common import AccessError


def take(conn, key: str, limit: int, window_seconds: int, *, code: str = "rate_limited",
         detail: str = "Too many requests; try again later.") -> int:
    """Count one event for ``key`` unless ``limit`` events are already in the last ``window_seconds``
    (then 429 ``code``). Returns the event id (for :func:`release`). Runs in ``conn``'s transaction:
    when the caller's transaction rolls back, the event is not counted."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("sqa-rate:" + key,))
    conn.execute("DELETE FROM rate_events WHERE key = %s AND at < now() - make_interval(secs => %s)",
                 (key, window_seconds))
    used = conn.execute("SELECT count(*) AS n FROM rate_events WHERE key = %s", (key,)).fetchone()["n"]
    if int(used) >= limit:
        raise AccessError(detail, code, 429)
    row = conn.execute("INSERT INTO rate_events (key) VALUES (%s) RETURNING id", (key,)).fetchone()
    return int(row["id"])


def release(conn, event_id: int) -> None:
    """Free a slot taken by :func:`take` before its window ends."""
    conn.execute("DELETE FROM rate_events WHERE id = %s", (event_id,))
