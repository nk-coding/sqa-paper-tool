"""Guard (Postgres, REORG §1/§2): migration 009 converts a pre-reorg database — collections become
related-work-only projects with their owner and editors, writing projects get their linked
collections' papers, chats and reports move into projects, papers held by nobody land in the
uploader's (requester's, first admin's) "Library (migrated)", confidential flags move to the project
papers and every user-wide agent token is revoked."""

from __future__ import annotations

import uuid

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from sqa_papers import db
from sqa_papers.config import settings

MIGRATION = "009_projects_own_everything.sql"


@pytest.fixture
def pre_reorg():
    """A scratch database migrated up to (not including) 009; yields an open connection."""
    base = settings.database_url
    try:
        admin = psycopg.connect(base, autocommit=True, connect_timeout=2)
    except Exception:  # noqa: BLE001
        pytest.skip("DATABASE_URL not reachable")
    name = f"sqa_reorg_{uuid.uuid4().hex[:10]}"
    admin.execute(f'CREATE DATABASE "{name}"')
    try:
        with psycopg.connect(make_conninfo(base, dbname=name), row_factory=dict_row) as conn:
            for path in db.migration_files():
                if path.name < MIGRATION:
                    conn.execute(path.read_text(encoding="utf-8"))
            conn.commit()
            yield conn
    finally:
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        admin.close()


def _one(conn, sql: str, *params):
    return conn.execute(sql, params).fetchone()


def _users(conn) -> dict[str, str]:
    ids = {}
    for i, (name, role) in enumerate([("root", "admin"), ("alice", "member"), ("bob", "member"),
                                      ("carol", "member")]):
        ids[name] = str(_one(conn, "INSERT INTO users (username, password_hash, role, created_at) "
                                   "VALUES (%s, 'x', %s, now() + %s * interval '1 second') RETURNING id",
                             name, role, i)["id"])
    return ids


def _paper(conn, ref: str, *, confidential: bool = False, created_by: str | None = None) -> str:
    return str(_one(conn, "INSERT INTO papers (ref, title, confidential, created_by) VALUES (%s, %s, %s, %s) "
                          "RETURNING id", ref, ref.upper(), confidential, created_by)["id"])


def _fixture(conn) -> dict[str, str]:
    u = _users(conn)
    p = {n: _paper(conn, f"doi:10.1/{n}", confidential=(n == "p1"), created_by=u["alice"])
         for n in ("p1", "p2", "p3", "p6")}
    p["p4"] = _paper(conn, "doi:10.1/p4")
    conn.execute("INSERT INTO paper_files (paper_id, sha256, size, version, uploaded_by) "
                 "VALUES (%s, 'aa', 1, 1, %s)", (p["p4"], u["bob"]))
    p["p5"] = _paper(conn, "doi:10.1/p5")
    conn.execute("INSERT INTO paper_requests (paper_id, user_id) VALUES (%s, %s)", (p["p5"], u["carol"]))
    conn.execute("UPDATE papers SET created_by = NULL WHERE id = %s", (p["p6"],))
    c1 = str(_one(conn, "INSERT INTO collections (name, description, owner_id) VALUES "
                        "('Survey refs', 'about attention', %s) RETURNING id", u["alice"])["id"])
    c2 = str(_one(conn, "INSERT INTO collections (name, owner_id) VALUES ('Orphaned', NULL) "
                        "RETURNING id")["id"])
    conn.execute("INSERT INTO collection_editors VALUES (%s, %s), (%s, %s)", (c1, u["bob"], c2, u["carol"]))
    conn.execute("INSERT INTO collection_papers (collection_id, paper_id, bibtex_key, entry) VALUES "
                 "(%s, %s, 'k1', '{\"type\": \"article\"}'), (%s, %s, NULL, NULL), (%s, %s, NULL, NULL)",
                 (c1, p["p1"], c1, p["p2"], c2, p["p2"]))
    w = str(_one(conn, "INSERT INTO projects (slug, title, owner_id) VALUES ('w-1', 'Thesis', %s) "
                       "RETURNING id", u["bob"])["id"])
    conn.execute("INSERT INTO project_members VALUES (%s, %s, 'owner')", (w, u["bob"]))
    conn.execute("INSERT INTO project_collections (project_id, collection_id) VALUES (%s, %s)", (w, c1))
    ch1 = _one(conn, "INSERT INTO chats (owner_id, collection_id) VALUES (%s, %s) RETURNING id",
               u["carol"], c1)
    ch2 = _one(conn, "INSERT INTO chats (owner_id, paper_ids) VALUES (%s, ARRAY[%s]::uuid[]) RETURNING id",
               u["alice"], p["p3"])
    r1 = _one(conn, "INSERT INTO reports (owner_id, chat_id, title) VALUES (%s, %s, 'r1') RETURNING id",
              u["carol"], ch1["id"])
    r2 = _one(conn, "INSERT INTO reports (owner_id, title) VALUES (%s, 'r2') RETURNING id", u["bob"])
    conn.execute("INSERT INTO api_tokens (user_id, name, prefix, secret_hash) VALUES (%s, 't', 'pfx1', 'h')",
                 (u["alice"],))
    return {**u, **p, "c1": c1, "c2": c2, "w": w, "ch1": str(ch1["id"]), "ch2": str(ch2["id"]),
            "r1": str(r1["id"]), "r2": str(r2["id"])}


def _project_of_collection(conn, name: str) -> dict:
    return _one(conn, "SELECT * FROM projects WHERE title = %s", name)


def _members(conn, project_id) -> dict[str, str]:
    return {str(r["user_id"]): r["role"] for r in conn.execute(
        "SELECT user_id, role FROM project_members WHERE project_id = %s", (project_id,))}


def _papers(conn, project_id) -> dict[str, dict]:
    return {str(r["paper_id"]): r for r in conn.execute(
        "SELECT * FROM project_papers WHERE project_id = %s", (project_id,))}


def _library(conn, user_id: str) -> str:
    return str(_one(conn, "SELECT id FROM projects WHERE title = 'Library (migrated)' AND owner_id = %s",
                    user_id)["id"])


def test_collections_become_related_work_projects_with_their_people_and_papers(pre_reorg):
    conn = pre_reorg
    ids = _fixture(conn)
    conn.execute((db.MIGRATIONS_DIR / MIGRATION).read_text(encoding="utf-8"))

    survey = _project_of_collection(conn, "Survey refs")
    assert survey["manuscript"] is False and survey["description"] == "about attention"
    assert str(survey["owner_id"]) == ids["alice"]
    assert _members(conn, survey["id"]) == {ids["alice"]: "owner", ids["bob"]: "editor",
                                            ids["carol"]: "viewer"}  # carol keeps her chat
    held = _papers(conn, survey["id"])
    assert set(held) == {ids["p1"], ids["p2"]}
    assert held[ids["p1"]]["confidential"] is True and held[ids["p1"]]["bibtex_key"] == "k1"
    assert held[ids["p2"]]["confidential"] is False and held[ids["p2"]]["source"] == "migrated"
    orphaned = _project_of_collection(conn, "Orphaned")
    assert str(orphaned["owner_id"]) == ids["carol"] and set(_papers(conn, orphaned["id"])) == {ids["p2"]}

    thesis = _papers(conn, ids["w"])
    assert set(thesis) == {ids["p1"], ids["p2"]} and thesis[ids["p1"]]["confidential"] is True
    assert _one(conn, "SELECT manuscript FROM projects WHERE id = %s", ids["w"])["manuscript"] is True


def test_chats_reports_and_loose_papers_find_a_project_and_old_tokens_are_revoked(pre_reorg):
    conn = pre_reorg
    ids = _fixture(conn)
    conn.execute((db.MIGRATIONS_DIR / MIGRATION).read_text(encoding="utf-8"))
    survey = str(_project_of_collection(conn, "Survey refs")["id"])

    rows = conn.execute("SELECT id, project_id FROM chats")
    chat_project = {str(r["id"]): str(r["project_id"]) for r in rows}
    assert chat_project[ids["ch1"]] == survey
    assert chat_project[ids["ch2"]] == _library(conn, ids["alice"])
    assert ids["p3"] in _papers(conn, _library(conn, ids["alice"]))
    rows = conn.execute("SELECT id, project_id FROM reports")
    report_project = {str(r["id"]): str(r["project_id"]) for r in rows}
    assert report_project == {ids["r1"]: survey, ids["r2"]: _library(conn, ids["bob"])}

    assert ids["p4"] in _papers(conn, _library(conn, ids["bob"]))      # uploader
    assert ids["p5"] in _papers(conn, _library(conn, ids["carol"]))    # requester
    assert ids["p6"] in _papers(conn, _library(conn, ids["root"]))     # nobody: the first admin
    assert _one(conn, "SELECT count(*) AS n FROM papers p WHERE NOT EXISTS "
                      "(SELECT 1 FROM project_papers pp WHERE pp.paper_id = p.id)")["n"] == 0
    assert _one(conn, "SELECT count(*) AS n FROM api_tokens WHERE revoked_at IS NULL")["n"] == 0
    nullable = {r["table_name"]: r["is_nullable"] for r in conn.execute(
        "SELECT table_name, is_nullable FROM information_schema.columns "
        "WHERE column_name = 'project_id' AND table_name IN ('chats', 'reports')")}
    assert nullable == {"chats": "NO", "reports": "NO"}
