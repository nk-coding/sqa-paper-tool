"""Per-project advisory lock shared by snapshots, push handling and restores.

Snapshots take the transaction-level lock; push handling holds the session-level lock on a
dedicated connection from before ``receive-pack`` runs until the push is applied, and does
its own database work on that connection (advisory locks are re-entrant per session).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from .. import db


def key(project_id) -> str:
    return f"sqa-git:{project_id}"


def xact_lock(conn, project_id) -> None:
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (key(project_id),))


@contextmanager
def held(project_id) -> Iterator:
    """A pooled connection holding the project's session lock for the ``with`` body.

    Work done on the connection is committed when the body ends normally, rolled back if
    it raises; the lock is released either way.
    """
    with db.connection() as conn:
        conn.execute("SELECT pg_advisory_lock(hashtext(%s))", (key(project_id),))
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
