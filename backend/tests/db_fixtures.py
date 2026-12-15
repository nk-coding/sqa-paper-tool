"""Helpers for the Postgres-backed guard tests (``test_db_*.py``).

Each test session gets its own throw-away database (``sqa_test_<hex>``) created through the
configured ``DATABASE_URL``; the shared ``settings`` object is pointed at it for the session
and restored afterwards. Tests skip when Postgres is unreachable.
"""

from __future__ import annotations

import re
import time
import uuid
from contextlib import contextmanager

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb

from sqa_papers import db
from sqa_papers.config import settings


def _set(name: str, value) -> object:
    """``Settings`` is frozen; tests override it in place so every importer sees the change."""
    old = getattr(settings, name)
    object.__setattr__(settings, name, value)
    return old


@contextmanager
def override(**values):
    old = {k: _set(k, v) for k, v in values.items()}
    try:
        yield
    finally:
        for k, v in old.items():
            _set(k, v)


def _reachable(url: str) -> bool:
    try:
        with psycopg.connect(url, connect_timeout=2):
            return True
    except Exception:  # noqa: BLE001
        return False


STALE_AFTER_S = 6 * 3600  # no test session runs this long; a full suite takes minutes
_TEMP_NAME = re.compile(r"^sqa_test_(\d{10})_[0-9a-f]{6}$")


def temp_db_name() -> str:
    """``sqa_test_<unix seconds>_<hex>``: the creation time lets a later session spot leftovers."""
    return f"sqa_test_{int(time.time())}_{uuid.uuid4().hex[:6]}"


def drop_stale_temp_dbs(admin: psycopg.Connection) -> None:
    """Drop throw-away databases of sessions that were killed before their teardown (a timeout, a
    kill, a full disk): each one would stay forever. Only names older than ``STALE_AFTER_S``, so
    sessions running in parallel keep theirs."""
    rows = admin.execute("SELECT datname FROM pg_database WHERE datname LIKE 'sqa_test_%'").fetchall()
    for (name,) in rows:
        m = _TEMP_NAME.match(name)
        if m and time.time() - int(m.group(1)) > STALE_AFTER_S:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="session")
def temp_db(tmp_path_factory):
    base = settings.database_url
    if not _reachable(base):
        pytest.skip("DATABASE_URL not reachable")
    name = temp_db_name()
    with psycopg.connect(base, autocommit=True) as admin:
        drop_stale_temp_dbs(admin)
        admin.execute(f'CREATE DATABASE "{name}"')
    url = make_conninfo(base, dbname=name)
    db.close_pool()
    old_url = _set("database_url", url)
    old_dir = _set("data_dir", tmp_path_factory.mktemp("data"))
    old_lookups = _set("metadata_lookups", False)
    old_llm = _set("llm_provider", "mock")
    try:
        db.run_migrations()
        yield url
    finally:
        db.close_pool()
        _set("database_url", old_url)
        _set("data_dir", old_dir)
        _set("metadata_lookups", old_lookups)
        _set("llm_provider", old_llm)
        with psycopg.connect(base, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="session")
def app(temp_db):
    from sqa_papers.api.app import create_app

    return create_app(with_mcp=False)


def signed_in(app, role: str = "member") -> tuple[TestClient, dict]:
    """A client with a fresh user's session cookie; returns (client, user row)."""
    from sqa_papers.auth import users

    name = f"u{uuid.uuid4().hex[:8]}"
    user = users.create_user(name, "password123", role=role)
    client = TestClient(app)
    resp = client.post("/api/auth/login", json={"username": name, "password": "password123"})
    assert resp.status_code == 200, resp.text
    return client, user


def add_member(owner: TestClient, project_id, user_id, role: str = "editor") -> None:
    """Make ``user_id`` a member the way people do (ADR 3 §11): the owner invites through the API,
    the invitee accepts (here directly, so tests need no client of the invitee)."""
    from sqa_papers.projects import invitations

    sent = owner.post(f"/api/projects/{project_id}/invitations", json={"user_id": str(user_id), "role": role})
    assert sent.status_code == 201, sent.text
    with db.connection() as conn:
        invitations.accept(conn, sent.json()["id"], str(user_id))


def agent_client(app, user_client: TestClient, scopes=("read", "register", "verify"),
                 project_id=None) -> tuple[TestClient, dict]:
    """A client authenticated by a fresh agent token of ``user_client``'s user. Tokens belong to one
    project: ``project_id`` (the user must be an editor there), else a new project of the user."""
    if project_id is None:
        made = user_client.post("/api/projects", json={"title": "Agent project", "template": "article"})
        assert made.status_code == 201, made.text
        project_id = made.json()["id"]
    created = user_client.post(f"/api/projects/{project_id}/tokens",
                               json={"name": "test-agent", "scopes": list(scopes)})
    assert created.status_code == 201, created.text
    body = {**created.json(), "project_id": str(project_id)}
    client = TestClient(app, headers={"Authorization": f"Bearer {body['secret']}"})
    return client, body


def ready_paper(*, sentences: int = 30, sentence_len: int = 200, section: str = "sec:1") -> dict:
    """Insert an analysed paper (no GROBID): paper + file + one section with ``sentences`` sentences."""
    ref = f"arxiv:2601.{uuid.uuid4().int % 100000:05d}"
    with db.connection() as conn:
        paper = conn.execute(
            "INSERT INTO papers (ref, title, state) VALUES (%s, %s, 'ready') RETURNING *",
            (ref, f"Paper {ref}"),
        ).fetchone()
        file = conn.execute(
            "INSERT INTO paper_files (paper_id, sha256, size, page_count, version, status) "
            "VALUES (%s, %s, 1, 1, 1, 'ready') RETURNING id",
            (paper["id"], uuid.uuid4().hex * 2),
        ).fetchone()
        conn.execute("UPDATE papers SET current_file_id = %s WHERE id = %s", (file["id"], paper["id"]))
        conn.execute("INSERT INTO paper_aliases (alias, paper_id, kind) VALUES (%s, %s, 'arxiv')",
                     (ref, paper["id"]))
        conn.execute(
            "INSERT INTO items (file_id, paper_id, kind, key, ordinal, label, text, locator, section_key) "
            "VALUES (%s, %s, 'section', %s, 0, '1 Introduction', 'Introduction', %s, %s)",
            (file["id"], paper["id"], section, Jsonb({"page": 1, "rects": []}), section),
        )
        for i in range(sentences):
            text = (f"Attention sentence {i} " + "x" * sentence_len)[:sentence_len]
            conn.execute(
                "INSERT INTO items (file_id, paper_id, kind, key, ordinal, text, locator, section_key) "
                "VALUES (%s, %s, 'sentence', %s, %s, %s, %s, %s)",
                (file["id"], paper["id"], f"s:{i}", i + 1, text,
                 Jsonb({"page": 1, "rects": [[10, 10 + i, 100, 20 + i]]}), section),
            )
    return {**paper, "current_file_id": file["id"]}


def clone_paper(paper_id, project_id) -> dict:
    """Another project's own row of the same work (ADR 3 §2): metadata, files, analysis copied."""
    with db.connection() as conn:
        new = conn.execute("SELECT sqa_clone_paper(%s, %s) AS id",
                           (str(paper_id), str(project_id))).fetchone()
        return conn.execute("SELECT * FROM papers WHERE id = %s", (new["id"],)).fetchone()


def tiny_pdf(text: str) -> bytes:
    """A one-page PDF whose text layer contains ``text`` (e.g. an arXiv id for auto-matching)."""
    from pdf_writer import text_pdf

    return text_pdf([[(72, 72, text)]])
