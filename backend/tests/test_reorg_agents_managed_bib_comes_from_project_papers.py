"""Guard (REORG §4): the managed ``sqa-refs.bib`` lists exactly the project's papers (confidential
ones only in the internal copy), keys never change when a paper leaves and comes back, an imported
BibTeX key is kept, ``bib/add`` by identifier makes the paper a project paper, user .bib entries
only match the project's own papers, and a project without manuscript gets no file."""
# ruff: noqa: F811

import uuid

from db_fixtures import ready_paper, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from reorg_agents_support import hold
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.auth import users
from sqa_papers.writing import refs


def _user() -> dict:
    return users.create_user(f"r{uuid.uuid4().hex[:8]}", "password123")


def _paper(author: str, year: int, title: str) -> dict:
    paper = ready_paper(sentences=2)
    with db.connection() as conn:
        conn.execute("UPDATE papers SET authors = %s, year = %s, title = %s WHERE id = %s",
                     (Jsonb([{"name": author}]), year, title, paper["id"]))
    return {**paper, "title": title}


def _bib(fakes, pid: str) -> str:
    with db.connection() as conn:
        refs.regenerate(conn, pid)
        row = refs.P.file_by_path(conn, pid, refs.BIB_PATH)
        return fakes.docs.read_text(conn, row["id"]) if row else ""


def test_the_managed_bib_lists_the_projects_papers_with_stable_keys(temp_db, fakes):
    pid, other = make_project(_user()), make_project(_user())
    a = _paper("Grace Hopper", 1952, "Compiling routines for machines")
    b = _paper("Alan Turing", 1950, "Computing machinery and intelligence")
    c = _paper("Edsger Dijkstra", 1968, "Go to statement considered harmful")
    hold(pid, a["id"])
    hold(pid, b["id"], confidential=True)
    hold(other, c["id"])
    bib = _bib(fakes, pid)
    assert "{hopper1952compiling," in bib and "{turing1950computing," in bib
    assert "Go to statement" not in bib  # another project's paper
    with db.connection() as conn:
        outside = refs.build_bib(conn, pid, hide_confidential=True)
    assert "{hopper1952compiling," in outside and "turing1950computing" not in outside
    with db.connection() as conn:
        conn.execute("DELETE FROM project_papers WHERE project_id = %s AND paper_id = %s", (pid, a["id"]))
        conn.execute("UPDATE papers SET title = 'Renamed later' WHERE id = %s", (a["id"],))
    assert "hopper1952" not in _bib(fakes, pid)  # left the project, key stays reserved …
    hold(pid, a["id"])
    assert "{hopper1952compiling," in _bib(fakes, pid)  # … and comes back unchanged


def test_an_imported_bibtex_key_becomes_the_managed_key(temp_db, fakes):
    pid = make_project(_user())
    paper = _paper("Barbara Liskov", 1987, "Data abstraction and hierarchy")
    hold(pid, paper["id"])
    with db.connection() as conn:
        conn.execute("UPDATE project_papers SET bibtex_key = 'liskov87', entry = %s WHERE paper_id = %s",
                     (Jsonb({"type": "inproceedings", "fields": {"title": "Data abstraction"}}), paper["id"]))
    assert "@inproceedings{liskov87," in _bib(fakes, pid)


def test_bib_add_by_identifier_adds_a_project_paper(temp_db, fakes):
    owner = _user()
    pid = make_project(owner)
    doi = f"10.5555/agents.{uuid.uuid4().hex[:8]}"
    with db.connection() as conn:
        added = refs.add(conn, pid, user_id=str(owner["id"]), identifier=doi, key="wanted2024")
        held = conn.execute("SELECT source FROM project_papers WHERE project_id = %s AND paper_id = %s",
                            (pid, added["paper_id"])).fetchone()
    assert added["key"] == "wanted2024" and held is not None
    assert "{wanted2024," in _bib(fakes, pid)


def test_user_bib_entries_match_only_the_projects_papers(temp_db, fakes):
    pid, other = make_project(_user()), make_project(_user())
    mine, theirs = ready_paper(), ready_paper()
    hold(pid, mine["id"])
    hold(other, theirs["id"])
    add_file(fakes, pid, "own.bib", f"@misc{{a, eprint = {{{mine['ref'][6:]}}}, archiveprefix = {{arXiv}}}}\n"
             f"@misc{{b, eprint = {{{theirs['ref'][6:]}}}, archiveprefix = {{arXiv}}}}\n")
    with db.connection() as conn:
        rows = {r["key"]: r for r in refs.entries(conn, pid)}
    assert rows["a"]["paper_id"] == str(mine["id"])
    assert rows["b"]["paper_id"] is None and rows["b"]["paper_ref"] is None


def test_a_project_without_manuscript_gets_no_bib_file(temp_db, fakes):
    pid = make_project(_user())
    with db.connection() as conn:
        conn.execute("UPDATE projects SET manuscript = false WHERE id = %s", (pid,))
    hold(pid, ready_paper()["id"])
    with db.connection() as conn:
        assert refs.regenerate(conn, pid) is False
        assert refs.P.file_by_path(conn, pid, refs.BIB_PATH) is None
