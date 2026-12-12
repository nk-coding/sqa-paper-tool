"""Guards: a build's source key lives in ``project_builds.source_sha256`` (migration 008), not in
``counts``; reuse of an identical finished build compares that column, and rows written before 008
(key hidden as ``counts._sources``) are migrated so they are still reused."""
# ruff: noqa: F811

from __future__ import annotations

from db_fixtures import app, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from test_projects_support import live_text, owner_with_project  # noqa: F401

from sqa_papers import db
from sqa_papers.builds import client, service

PDF = b"%PDF-1.5\n%%EOF\n"
MIGRATION = next(p for p in db.migration_files() if p.name.startswith("008_"))


def _fake(calls: list):
    def compile_(project_id, engine, main, sources, timeout):
        calls.append(main)
        result = {"status": "success", "exit_code": 0, "duration_ms": 5, "latexmk_output": ""}
        return result, {"output.pdf": PDF}
    return compile_


def _key(pid: str) -> str:
    with db.connection() as conn:
        project = conn.execute("SELECT engine, main_path FROM projects WHERE id = %s", (pid,)).fetchone()
        return service.source_key(project["engine"], project["main_path"], service.sources(conn, pid))


def test_a_build_stores_its_source_key_in_its_own_column(app, live_text, monkeypatch):
    calls: list = []
    monkeypatch.setattr(client, "compile", _fake(calls))
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    first = owner.post(f"/api/projects/{pid}/compile").json()
    assert owner.post(f"/api/projects/{pid}/compile").json()["number"] == first["number"]
    assert len(calls) == 1
    with db.connection() as conn:
        row = conn.execute("SELECT source_sha256, counts FROM project_builds WHERE id = %s",
                           (first["id"],)).fetchone()
    assert row["source_sha256"] == _key(pid) and "_sources" not in row["counts"]
    assert "source_sha256" not in first and "_sources" not in first["counts"]


def test_builds_from_before_the_column_are_migrated_and_reused(app, live_text, monkeypatch):
    calls: list = []
    monkeypatch.setattr(client, "compile", _fake(calls))
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    key = _key(pid)
    with db.connection() as conn:
        old = conn.execute(
            """INSERT INTO project_builds (project_id, number, status, engine, main_path, finished_at, counts)
               SELECT id, 1, 'success', engine, main_path, now(), %s FROM projects WHERE id = %s
               RETURNING id""", (Jsonb({"errors": 0, "_sources": key}), pid)).fetchone()
        conn.execute(MIGRATION.read_text(encoding="utf-8"))  # idempotent; moves the hidden key
        row = conn.execute("SELECT source_sha256, counts FROM project_builds WHERE id = %s",
                           (old["id"],)).fetchone()
    assert row["source_sha256"] == key and row["counts"] == {"errors": 0}
    assert owner.post(f"/api/projects/{pid}/compile").json()["number"] == 1 and calls == []
