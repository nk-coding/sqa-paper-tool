"""Shared fixtures. DB-backed tests skip when DATABASE_URL is unreachable."""

from __future__ import annotations

import os

import pytest

# Tests talk plain HTTP to the TestClient (and to live API subprocesses, which inherit this):
# the transport policy (docs/develop/auth.md) needs the explicit test-mode switch. Set before any
# test imports sqa_papers.config, which builds the settings once.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("ALLOW_INSECURE_HTTP", "true")


def _db_available() -> bool:
    try:
        import psycopg

        from sqa_papers.config import settings

        with psycopg.connect(settings.database_url, connect_timeout=2):
            return True
    except Exception:  # noqa: BLE001
        return False


DB_AVAILABLE = _db_available()

requires_db = pytest.mark.skipif(not DB_AVAILABLE, reason="DATABASE_URL not reachable")


@pytest.fixture(scope="session")
def migrated_db():
    if not DB_AVAILABLE:
        pytest.skip("DATABASE_URL not reachable")
    from sqa_papers import db

    db.run_migrations()
    yield db
    db.close_pool()
