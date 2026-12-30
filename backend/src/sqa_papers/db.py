"""Postgres access: one psycopg3 pool, a connection context manager and the migration runner.

Raw SQL, rows as dicts. ``connection()`` commits on a clean exit and rolls back on error.
Migrations are ``sqa_papers/migrations/NNN_name.sql`` applied in order and recorded in
``schema_migrations``; each file runs in its own transaction. A migration that needs application code
(recomputing fingerprints, say) adds a **data step** ``NNN_name.py`` with ``run(conn)``: data steps run
after every pending SQL file, in order, each in its own transaction and recorded under its file name,
so they see the final schema and the code they ship with (on a fresh database they find nothing to do).
"""

from __future__ import annotations

import functools
import importlib
import json
import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import set_json_dumps
from psycopg_pool import ConnectionPool

from .config import settings

log = logging.getLogger(__name__)

# Jsonb payloads routinely carry UUIDs and datetimes (ids, timestamps); store them as strings.
set_json_dumps(functools.partial(json.dumps, default=str))

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

_pool: ConnectionPool | None = None
_pool_lock = threading.Lock()

# Session settings of every pooled connection (docs/develop/architecture.md, "Jobs"). A transaction
# left open by a bug (a connection leaked mid-transaction, a request that died between statements)
# would hold its row locks forever and wedge everyone waiting on them; Postgres ends such a session.
# The worker and the API each add a ``lock_timeout`` (``set_session``) so their own waits fail loudly.
_session: dict[str, str] = {"idle_in_transaction_session_timeout": "10min"}


def set_session(**values: str) -> None:
    """Add Postgres settings to every pooled connection opened from now on (``lock_timeout="2min"``)."""
    _session.update(values)


def _configure(conn: psycopg.Connection) -> None:
    conn.row_factory = dict_row
    for name, value in _session.items():
        conn.execute("SELECT set_config(%s, %s, false)", (name, value))
    conn.commit()  # the pool takes the connection back only when it is idle


def get_pool() -> ConnectionPool:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ConnectionPool(
                settings.database_url,
                min_size=1,
                max_size=10,
                kwargs={"row_factory": dict_row},
                configure=_configure,
                open=True,
            )
        return _pool


def pool_open() -> bool:
    """Whether this process has opened its pool (a process that never touched the database has not)."""
    return _pool is not None


def close_pool() -> None:
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    """A pooled connection in a transaction: commit on exit, rollback on exception."""
    with get_pool().connection() as conn:
        yield conn


def migration_files() -> list[Path]:
    files = [p for p in MIGRATIONS_DIR.glob("*.sql") if p.name[:3].isdigit()]
    return sorted(files, key=lambda p: p.name)


def data_steps() -> list[Path]:
    files = [p for p in MIGRATIONS_DIR.glob("*.py") if p.name[:3].isdigit()]
    return sorted(files, key=lambda p: p.name)


def _run_data_steps(conn: psycopg.Connection, done: set[str]) -> list[str]:
    applied = []
    for path in data_steps():
        if path.name in done:
            continue
        log.info("running data step %s", path.name)
        with conn.transaction():
            importlib.import_module(f"{__package__}.migrations.{path.stem}").run(conn)
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
        applied.append(path.name)
    return applied


def run_migrations() -> list[str]:
    """Apply pending migrations; returns the names applied."""
    applied: list[str] = []
    with connection() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        conn.commit()
        done = {r["name"] for r in conn.execute("SELECT name FROM schema_migrations").fetchall()}
        for path in migration_files():
            if path.name in done:
                continue
            log.info("applying migration %s", path.name)
            with conn.transaction():
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
            applied.append(path.name)
        applied += _run_data_steps(conn, done)
    return applied


def ping() -> bool:
    """A quick direct connect (not via the pool, whose checkout waits up to 30 s)."""
    try:
        with psycopg.connect(settings.database_url, connect_timeout=3) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:  # noqa: BLE001 - health check reports, never raises
        return False
