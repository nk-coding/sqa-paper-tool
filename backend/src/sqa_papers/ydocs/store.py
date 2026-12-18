"""Postgres persistence of Yjs documents (tables ``ydoc_updates`` and ``ydoc_snapshots``).

Every append inserts one update, marks the project dirty (git snapshot) and its sources changed
(automatic build, ``builds.auto``) and ``NOTIFY ydoc '<file_id>:<id>'``
(delivered on commit) so live rooms in every process apply it.

Compaction merges a file's updates into ``ydoc_snapshots`` and deletes the merged rows in the
same transaction. Safe against concurrent appends: an append holds a *shared* per-file
advisory lock until it commits, compaction needs the *exclusive* one (``try``; it skips when
busy). So when compaction runs, every update id already handed out for the file is committed
and visible, and later appends get higher ids. Readers load snapshot + later updates in a
single statement (one MVCC snapshot), so they never see the snapshot without the rows it
replaced or vice versa.
"""

from __future__ import annotations

import logging

import psycopg

from ..builds.auto import DIAGRAM_SOURCE, sources_changed
from .model import Actor
from .text import load_doc

log = logging.getLogger(__name__)

COMPACT_AFTER = 200  # updates since the last snapshot

_LOCK_KEY = "hashtextextended(%s::text, 7)"


# A diagram source edited live: its browser exports the PDF, whose upload starts the build.
_EXPORTED = f"%(live)s AND (SELECT path FROM f) ~ '{DIAGRAM_SOURCE}'"


def _append_sql(urgent: bool) -> str:
    return f"""
    WITH ins AS (
        INSERT INTO ydoc_updates (file_id, update, origin, user_id, token_id, share_link_id)
        VALUES (%(file_id)s, %(update)s, %(origin)s, %(user_id)s, %(token_id)s, %(share_link_id)s)
        RETURNING id, file_id
    ), f AS (
        UPDATE project_files SET updated_at = now() WHERE id = %(file_id)s RETURNING project_id, path
    ), p AS (
        UPDATE projects
        SET dirty_at = coalesce(dirty_at, now()), updated_at = now(), {sources_changed(urgent, _EXPORTED)}
        WHERE id = (SELECT project_id FROM f)
    )
    SELECT id, pg_notify('ydoc', file_id::text || ':' || id::text) FROM ins
    """


_APPEND_SQL = {urgent: _append_sql(urgent) for urgent in (False, True)}

_LOAD_SQL = """
SELECT 0 AS part, state AS data, upto_update_id AS id FROM ydoc_snapshots WHERE file_id = %(f)s
UNION ALL
SELECT 1, update, id FROM ydoc_updates
WHERE file_id = %(f)s
  AND id > coalesce((SELECT upto_update_id FROM ydoc_snapshots WHERE file_id = %(f)s), 0)
ORDER BY part, id
"""


def append(conn: psycopg.Connection, file_id: str, update: bytes, actor: Actor, urgent: bool = False,
           live: bool = False) -> int:
    """Store one update; returns its id. Compacts the file's log when it grew long. ``urgent``: the
    edit was finished in one go (``builds.auto.is_big_edit``), so the automatic build starts at once;
    ``live``: it came from an editor's room, so a diagram source's edit waits for its exported PDF."""
    conn.execute(f"SELECT pg_advisory_xact_lock_shared({_LOCK_KEY})", (str(file_id),))
    row = conn.execute(_APPEND_SQL[urgent], {
        "file_id": file_id, "update": update, "origin": actor.origin, "user_id": actor.user_id,
        "token_id": actor.token_id, "share_link_id": actor.share_link_id, "live": live,
    }).fetchone()
    if pending_count(conn, file_id) > COMPACT_AFTER:
        compact(conn, file_id)
    return row["id"]


def pending_count(conn: psycopg.Connection, file_id: str) -> int:
    row = conn.execute("SELECT count(*) AS n FROM ydoc_updates WHERE file_id = %s", (file_id,)).fetchone()
    return row["n"]


def load_updates(conn: psycopg.Connection, file_id: str) -> tuple[list[bytes], int]:
    """Snapshot state (if any) followed by the later updates, plus the highest update id covered."""
    rows = conn.execute(_LOAD_SQL, {"f": file_id}).fetchall()
    return [bytes(r["data"]) for r in rows], max((r["id"] for r in rows), default=0)


def load_state(conn: psycopg.Connection, file_id: str) -> bytes:
    """The file's whole document as one update (empty document → ``b"\\x00\\x00"``)."""
    updates, _ = load_updates(conn, file_id)
    doc, _ = load_doc(None)
    for update in updates:
        doc.apply_update(update)
    return doc.get_update()


def get_update(conn: psycopg.Connection, update_id: int) -> dict | None:
    return conn.execute(
        "SELECT id, file_id, update, origin FROM ydoc_updates WHERE id = %s", (update_id,)
    ).fetchone()


def compact(conn: psycopg.Connection, file_id: str) -> bool:
    """Merge the file's updates into its snapshot; False when an append is in flight."""
    got = conn.execute(f"SELECT pg_try_advisory_xact_lock({_LOCK_KEY}) AS ok", (str(file_id),)).fetchone()
    if not got["ok"]:
        return False
    updates, upto = load_updates(conn, file_id)
    if len(updates) <= 1:
        return True
    doc, _ = load_doc(None)
    for update in updates:
        doc.apply_update(update)
    conn.execute(
        "INSERT INTO ydoc_snapshots (file_id, state, upto_update_id) VALUES (%s, %s, %s) "
        "ON CONFLICT (file_id) DO UPDATE SET state = excluded.state, "
        "upto_update_id = excluded.upto_update_id, updated_at = now() "
        "WHERE ydoc_snapshots.upto_update_id < excluded.upto_update_id",
        (file_id, doc.get_update(), upto),
    )
    # Who wrote to the file outlives the per-update rows (four-eyes attribution, ADR 3 §5).
    conn.execute(
        "INSERT INTO file_editors (file_id, user_id, last_at) SELECT file_id, user_id, max(at) "
        "FROM ydoc_updates WHERE file_id = %s AND id <= %s AND user_id IS NOT NULL "
        "GROUP BY file_id, user_id ON CONFLICT (file_id, user_id) "
        "DO UPDATE SET last_at = greatest(file_editors.last_at, excluded.last_at)",
        (file_id, upto))
    conn.execute("DELETE FROM ydoc_updates WHERE file_id = %s AND id <= %s", (file_id, upto))
    log.debug("compacted ydoc %s up to %s (%d parts)", file_id, upto, len(updates))
    return True


def max_update_id(conn: psycopg.Connection, project_id: str) -> int:
    """Highest update id of any file of the project (compacted ones included)."""
    row = conn.execute(
        "SELECT greatest("
        " (SELECT max(u.id) FROM ydoc_updates u JOIN project_files f ON f.id = u.file_id"
        "  WHERE f.project_id = %(p)s),"
        " (SELECT max(s.upto_update_id) FROM ydoc_snapshots s JOIN project_files f ON f.id = s.file_id"
        "  WHERE f.project_id = %(p)s)) AS m",
        {"p": project_id},
    ).fetchone()
    return row["m"] or 0
