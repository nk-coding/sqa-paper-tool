"""Guard for the API's lock waits (docs/develop/architecture.md): a project delete that ran for minutes held
its row locks, every request touching the project waited without limit, and together they used up the
connection pool, so the whole platform stalled. The API's connections now carry a ``lock_timeout``; a wait
that passes it answers 503 ``busy`` (REST and agent tools) and changes nothing. Waiting for the project's
git lock is meant and keeps its longer limit, without lending it to the rest of the transaction."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

import argparse
from contextlib import contextmanager

import psycopg
import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient

from sqa_papers import cli, db
from sqa_papers.api import app as api_app
from sqa_papers.config import settings
from sqa_papers.gitrepo import lock


@pytest.fixture
def quick(app, monkeypatch):
    """The app with its lifespan run (it sets the lock timeout), waiting 200 ms instead of 10 s."""
    monkeypatch.setattr(db, "_session", dict(db._session))
    monkeypatch.setattr(api_app, "LOCK_TIMEOUT", "200ms")
    db.close_pool()
    with TestClient(app):
        yield app
    db.close_pool()  # the next test's connections get the usual settings


@contextmanager
def _row_locked(project_id: str):
    with psycopg.connect(settings.database_url) as holder:
        holder.execute("SELECT 1 FROM projects WHERE id = %s FOR UPDATE", (project_id,))
        yield
        holder.rollback()


def _project(client: TestClient) -> str:
    made = client.post("/api/projects", json={"title": "Locked", "template": "article"})
    assert made.status_code == 201, made.text
    return made.json()["id"]


def test_the_limit_is_well_below_the_wait_for_a_pooled_connection():
    assert api_app.LOCK_TIMEOUT == "10s"
    assert db.get_pool().timeout >= 30


def test_a_request_behind_a_locked_project_answers_busy_and_works_again_afterwards(quick):
    client, _ = signed_in(quick)
    pid = _project(client)
    with _row_locked(pid):
        for method, body in (("PATCH", {"title": "New"}), ("DELETE", None)):
            got = client.request(method, f"/api/projects/{pid}", json=body)
            assert (got.status_code, got.json()["code"]) == (503, "busy"), got.text
            assert int(got.headers["retry-after"]) > 0
    assert client.get(f"/api/projects/{pid}").json()["title"] == "Locked"
    assert client.patch(f"/api/projects/{pid}", json={"title": "New"}).status_code == 200


def test_an_agent_tool_behind_a_lock_answers_busy_and_is_audited(quick, monkeypatch):
    from sqa_papers.access import tools

    client, _ = signed_in(quick)
    agent, token = agent_client(quick, client)

    def stuck(conn, viewer):
        conn.execute("SELECT pg_advisory_xact_lock(4243)")

    monkeypatch.setitem(tools.TOOLS, "t_stuck", tools.Tool("t_stuck", "read", "waits", stuck))
    with psycopg.connect(settings.database_url) as holder:
        holder.execute("SELECT pg_advisory_xact_lock(4243)")
        got = agent.post("/api/v1/agent/tools/t_stuck", json={})
    assert (got.status_code, got.json()["code"]) == (503, "busy"), got.text
    with db.connection() as conn:
        row = conn.execute("SELECT status FROM audit_log WHERE project_id = %s ORDER BY id DESC LIMIT 1",
                           (token["project_id"],)).fetchone()
    assert row["status"] == "busy"


def test_the_git_lock_waits_longer_and_leaves_the_usual_limit_to_the_rest(quick, monkeypatch):
    def limit(conn) -> str:
        return conn.execute("SHOW lock_timeout").fetchone()["lock_timeout"]

    assert lock.LOCK_WAIT == "2min"
    with db.connection() as conn:
        lock.xact_lock(conn, "p")
        assert limit(conn) == "200ms"
    with lock.held("p") as conn:
        assert limit(conn) == "200ms"
        monkeypatch.setattr(lock, "LOCK_WAIT", "300ms")
        with pytest.raises(psycopg.errors.LockNotAvailable), db.connection() as second:
            lock.xact_lock(second, "p")


def test_serving_starts_with_a_fresh_pool_after_the_migrations(temp_db, monkeypatch):
    import uvicorn

    opened = []
    monkeypatch.setattr(uvicorn, "run", lambda *_, **__: opened.append(db.pool_open()))
    cli.cmd_serve(argparse.Namespace(no_migrate=False, reload=False, host=None, port=None))
    assert opened == [False]
