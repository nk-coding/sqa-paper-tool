"""Per-project advisory lock shared by snapshots, push handling and restores.

Snapshots take the transaction-level lock; push handling holds the session-level lock on a
dedicated connection from before ``receive-pack`` runs until the push is applied, and does
its own database work on that connection (advisory locks are re-entrant per session).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from .. import db

# Waiting for this lock is meant (a restore or a second push behind a running push), so it may take
# longer than the API's general ``lock_timeout`` (api/app.py) allows.
LOCK_WAIT = "2min"


def key(project_id) -> str:
    return f"sqa-git:{project_id}"


def _lock(conn, function: str, project_id) -> None:
    """Take the lock with ``LOCK_WAIT``; the transaction's other waits keep the session's limit."""
    usual = conn.execute("SELECT current_setting('lock_timeout') AS value").fetchone()["value"]
    conn.execute("SELECT set_config('lock_timeout', %s, true)", (LOCK_WAIT,))
    conn.execute(f"SELECT {function}(hashtext(%s))", (key(project_id),))
    conn.execute("SELECT set_config('lock_timeout', %s, true)", (usual,))


def xact_lock(conn, project_id) -> None:
    _lock(conn, "pg_advisory_xact_lock", project_id)


@contextmanager
def held(project_id) -> Iterator:
    """A pooled connection holding the project's session lock for the ``with`` body.

    Work done on the connection is committed when the body ends normally, rolled back if
    it raises; the lock is released either way.
    """
    with db.connection() as conn:
        _lock(conn, "pg_advisory_lock", project_id)
        conn.commit()
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.execute("SELECT pg_advisory_unlock(hashtext(%s))", (key(project_id),))
            conn.commit()
