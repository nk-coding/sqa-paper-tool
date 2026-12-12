"""Guard: a paper added before its metadata is known gets a placeholder key (``anonpaper…``); once
author, year or title arrive the key is re-derived, unless a .tex file already cites the placeholder
(then it stays, like every managed key)."""
# ruff: noqa: F811  (fixtures are imported and used as arguments)

import uuid

from db_fixtures import ready_paper, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.auth import users
from sqa_papers.writing import refs


def _project_with_bare_paper() -> tuple[str, str]:
    pid = make_project(users.create_user(f"w{uuid.uuid4().hex[:8]}", "password123"))
    paper = ready_paper(sentences=2)
    with db.connection() as conn:
        conn.execute("UPDATE papers SET authors = '[]'::jsonb, year = NULL, title = '' WHERE id = %s",
                     (paper["id"],))
        conn.execute("INSERT INTO project_papers (project_id, paper_id) VALUES (%s, %s)", (pid, paper["id"]))
        refs.regenerate(conn, pid)
    return pid, str(paper["id"])


def _metadata_arrives(pid: str, paper_id: str) -> str:
    with db.connection() as conn:
        conn.execute("UPDATE papers SET authors = %s, year = 2017, title = 'Attention is all you need' "
                     "WHERE id = %s", (Jsonb([{"name": "Ashish Vaswani"}]), paper_id))
        refs.regenerate(conn, pid)
        return refs.managed_keys(conn, pid)[paper_id]


def test_a_placeholder_key_is_replaced_once_metadata_is_known(temp_db, fakes):
    pid, paper_id = _project_with_bare_paper()
    with db.connection() as conn:
        assert refs.managed_keys(conn, pid)[paper_id] == "anonpaper"
    assert _metadata_arrives(pid, paper_id) == "vaswani2017attention"


def test_a_cited_placeholder_key_stays(temp_db, fakes):
    pid, paper_id = _project_with_bare_paper()
    add_file(fakes, pid, "main.tex", "As shown \\cite{anonpaper}.\n")
    assert _metadata_arrives(pid, paper_id) == "anonpaper"
