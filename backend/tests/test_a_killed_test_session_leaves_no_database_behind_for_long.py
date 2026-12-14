"""A test session that is killed before its teardown leaves its ``sqa_test_*`` database behind. The
next session drops those older than ``STALE_AFTER_S`` and keeps younger ones, which may belong to a
session running in parallel (2026-12-14: ~350 leftovers filled the dev machine's disk)."""

import time

import psycopg
import pytest
from db_fixtures import STALE_AFTER_S, drop_stale_temp_dbs, temp_db, temp_db_name  # noqa: F401

from sqa_papers.config import settings


def _exists(admin, name: str) -> bool:
    return admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone() is not None


@pytest.mark.usefixtures("temp_db")
def test_stale_test_databases_are_dropped_and_young_ones_kept():
    old = f"sqa_test_{int(time.time()) - STALE_AFTER_S - 60}_abcdef"
    young = temp_db_name()
    with psycopg.connect(settings.database_url, autocommit=True) as admin:
        for name in (old, young):
            admin.execute(f'CREATE DATABASE "{name}"')
        try:
            drop_stale_temp_dbs(admin)
            assert not _exists(admin, old)
            assert _exists(admin, young)
        finally:
            for name in (old, young):
                admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def test_the_session_database_name_carries_its_creation_time():
    name = temp_db_name()
    stamp = int(name.split("_")[2])
    assert abs(stamp - time.time()) < 5
