"""A scratch database as it was before migration 020 (papers shared by projects), for the guards of the
paper split and of what it means for stored fingerprints."""

from __future__ import annotations

import uuid

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from sqa_papers import db
from sqa_papers.config import settings

MIGRATION = "020_project_owned_papers.sql"


@pytest.fixture
def before_020():
    """A scratch database migrated up to (not including) 020; yields an open connection."""
    base = settings.database_url
    try:
        admin = psycopg.connect(base, autocommit=True, connect_timeout=2)
    except Exception:  # noqa: BLE001
        pytest.skip("DATABASE_URL not reachable")
    name = f"sqa_split_{uuid.uuid4().hex[:10]}"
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


def one(conn, sql: str, *params):
    return conn.execute(sql, params).fetchone()


def new_project(conn, owner: str, title: str) -> str:
    return str(
        one(
            conn,
            "INSERT INTO projects (title, slug, owner_id) VALUES (%s, %s, %s) RETURNING id",
            title,
            f"{title.lower()}-{uuid.uuid4().hex[:6]}",
            owner,
        )["id"]
    )


def shared_paper(conn) -> tuple[str, str]:
    """A paper with an analysed file (section, sentence, link, chunk); returns (paper, file)."""
    paper = str(
        one(
            conn,
            "INSERT INTO papers (ref, title, doi, state) VALUES ('doi:10.5555/x', "
            "'Shared title', '10.5555/x', 'ready') RETURNING id",
        )["id"]
    )
    conn.execute(
        "INSERT INTO paper_aliases (alias, paper_id, kind) VALUES ('doi:10.5555/x', %s, 'doi'), "
        "('title:shared title', %s, 'title')",
        (paper, paper),
    )
    file = str(
        one(
            conn,
            "INSERT INTO paper_files (paper_id, sha256, size, version, status) "
            "VALUES (%s, %s, 1, 1, 'ready') RETURNING id",
            paper,
            "ab" * 32,
        )["id"]
    )
    conn.execute("UPDATE papers SET current_file_id = %s WHERE id = %s", (file, paper))
    sec = one(
        conn,
        "INSERT INTO items (file_id, paper_id, kind, key, text) VALUES (%s, %s, 'section', "
        "'sec:1', 'Intro') RETURNING id",
        file,
        paper,
    )["id"]
    sent = one(
        conn,
        "INSERT INTO items (file_id, paper_id, kind, key, text, parent_id) VALUES "
        "(%s, %s, 'sentence', 's:1', 'A claim.', %s) RETURNING id",
        file,
        paper,
        sec,
    )["id"]
    conn.execute("INSERT INTO item_links (src_id, dst_id, kind) VALUES (%s, %s, 'in_section')", (sent, sec))
    conn.execute(
        "INSERT INTO chunks (file_id, paper_id, text, item_ids) VALUES (%s, %s, 'A claim.', %s)",
        (file, paper, [sent]),
    )
    return paper, file
