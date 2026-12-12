"""Guard: a managed citation key is assigned once and never changes by itself — not when the paper's
metadata changes, not when the paper leaves the project and comes back; clashes get a/b suffixes.
Only an editor changes it, explicitly, in the paper's BibTeX entry
(``test_writing_a_paper_key_changes_only_to_a_free_key.py``)."""
# ruff: noqa: F811  (fixtures are imported and used as arguments)

import uuid

from db_fixtures import ready_paper, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.auth import users
from sqa_papers.writing import refs


def _user() -> dict:
    return users.create_user(f"w{uuid.uuid4().hex[:8]}", "password123")


def _paper(author: str, year: int, title: str, project_id: str | None = None) -> dict:
    """An analysed paper, held by ``project_id`` when given."""
    paper = ready_paper(sentences=2)
    if project_id:
        with db.connection() as conn:
            conn.execute("INSERT INTO project_papers (project_id, paper_id) VALUES (%s, %s)",
                         (project_id, paper["id"]))
    with db.connection() as conn:
        conn.execute(
            "UPDATE papers SET authors = %s, year = %s, title = %s WHERE id = %s",
            (Jsonb([{"name": author}]), year, title, paper["id"]),
        )
    return paper


def _keys(pid: str) -> dict[str, str]:
    with db.connection() as conn:
        return refs.managed_keys(conn, pid)


def test_managed_keys_survive_metadata_changes_and_relinking(temp_db, fakes):
    owner = _user()
    pid = make_project(owner)
    a = _paper("Ashish Vaswani", 2017, "Attention is all you need", pid)
    b = _paper("Ashish Vaswani", 2017, "Attention for vision", pid)
    with db.connection() as conn:
        refs.regenerate(conn, pid)
    first = _keys(pid)
    assert sorted(first.values()) == ["vaswani2017attention", "vaswani2017attentiona"]

    with db.connection() as conn:  # metadata changes: keys stay, the entry text follows
        conn.execute(
            "UPDATE papers SET title = 'Completely different', year = 2020, authors = %s WHERE id = %s",
            (Jsonb([{"name": "Someone Else"}]), a["id"]),
        )
        refs.regenerate(conn, pid)
        conn.execute("DELETE FROM project_papers WHERE project_id = %s", (pid,))
        refs.regenerate(conn, pid)
        bib = fakes.docs.read_text(conn, refs.P.file_by_path(conn, pid, refs.BIB_PATH)["id"])
    assert "@" not in bib  # removed from the project: entries leave the file …
    with db.connection() as conn:
        conn.execute("INSERT INTO project_papers (project_id, paper_id) VALUES (%s, %s), (%s, %s)",
                     (pid, a["id"], pid, b["id"]))
        refs.regenerate(conn, pid)
        bib = fakes.docs.read_text(conn, refs.P.file_by_path(conn, pid, refs.BIB_PATH)["id"])
    assert _keys(pid) == first  # … but come back with the very same keys
    assert "{" + first[str(a["id"])] + "," in bib and "Completely different" in bib


def test_the_generated_bib_is_read_only_and_marked(temp_db, fakes):
    owner = _user()
    pid = make_project(owner)
    paper = _paper("Ada Lovelace", 1843, "Notes on the analytical engine", pid)
    with db.connection() as conn:
        key = refs.add(conn, pid, user_id=owner["id"], paper_id=str(paper["id"]))["key"]
        row = refs.P.file_by_path(conn, pid, refs.BIB_PATH)
        again = refs.add(conn, pid, user_id=owner["id"], paper_id=str(paper["id"]))["key"]
    assert key == again == "lovelace1843notes"
    assert row["generated"] == "sqa-refs"
    assert [w[2].origin for w in fakes.docs.writes] == []  # created once, unchanged since
    assert "refs" in {e[1] for e in fakes.events.sent}


def test_unresolved_keys_are_listed_with_their_sites(temp_db, fakes):
    owner = _user()
    pid = make_project(owner)
    paper = _paper("Grace Hopper", 1952, "The education of a computer", pid)
    with db.connection() as conn:
        key = refs.add(conn, pid, user_id=owner["id"], paper_id=str(paper["id"]))["key"]
    add_file(fakes, pid, "main.tex", f"Known \\cite{{{key}}}.\nUnknown \\citep{{nobody2020,{key}}}.\n")
    add_file(fakes, pid, "own.bib", "@misc{mine, title={Mine}}\n")
    add_file(fakes, pid, "sec.tex", "Mine \\cite{mine} and \\cite{nobody2020}.\n")
    with db.connection() as conn:
        out = refs.unresolved(conn, pid)
    assert out == [
        {
            "key": "nobody2020",
            "sites": [
                {"path": "main.tex", "line": 2, "file_id": out[0]["sites"][0]["file_id"]},
                {"path": "sec.tex", "line": 1, "file_id": out[0]["sites"][1]["file_id"]},
            ],
        }
    ]
