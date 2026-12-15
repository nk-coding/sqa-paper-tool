"""Shared fixtures. DB-backed tests skip when DATABASE_URL is unreachable."""

from __future__ import annotations

import os

import pytest

# Tests talk plain HTTP to the TestClient (and to live API subprocesses, which inherit this):
# the transport policy (docs/develop/auth.md) needs the explicit test-mode switch. Set before any
# test imports sqa_papers.config, which builds the settings once.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("ALLOW_INSECURE_HTTP", "true")


def app_origin() -> str:
    """The Origin a browser on the app sends (the origin check, docs/develop/auth.md)."""
    from sqa_papers.api.origin import origin_of
    from sqa_papers.config import settings

    return origin_of(settings.public_base_url)


def _send_the_app_origin() -> None:
    """Every TestClient request (and websocket handshake) carries the app's Origin unless the test
    sets one itself, as a browser on the app would; cookie-authenticated writes need it."""
    from starlette.testclient import TestClient

    build = TestClient.build_request

    def build_request(self, *args, **kwargs):
        request = build(self, *args, **kwargs)
        request.headers.setdefault("origin", app_origin())
        return request

    TestClient.build_request = build_request


_send_the_app_origin()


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
