"""Guard: a project paper's BibTeX entry can be edited. The edited entry is what sqa-refs.bib holds
(and keeps holding when the file is regenerated after metadata changes), it belongs to this project
only, a paper's first entry is written from its metadata once and then kept, and broken input is refused
with its line number."""
# ruff: noqa: F811  (fixtures are imported and used as arguments)

import uuid

import pytest
from db_fixtures import clone_paper, ready_paper, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from writing_fakes import fakes, make_project  # noqa: F401

from sqa_papers import bibtex, db, jobs
from sqa_papers.access.common import AccessError
from sqa_papers.auth import users
from sqa_papers.writing import paper_bib, refs
from sqa_papers.writing.project import Who

EDITED = """@inproceedings{{{key},
  author = {{Ashish Vaswani and Noam Shazeer}},
  title = {{{{Attention}} Is All You Need}},
  booktitle = {{Advances in Neural Information Processing Systems}},
  year = 2017,
}}
"""


def _project_with(paper: dict, *, clone: bool = False) -> tuple[str, Who]:
    owner = users.create_user(f"w{uuid.uuid4().hex[:8]}", "password123")
    pid = make_project(owner)
    if clone:  # another project's own row of the same work (ADR 3 §2)
        paper = clone_paper(paper["id"], pid)
    with db.connection() as conn:
        conn.execute("INSERT INTO project_papers (project_id, paper_id) VALUES (%s, %s)", (pid, paper["id"]))
        refs.regenerate(conn, pid)
    return pid, Who(project_id=pid, role="owner", user_id=str(owner["id"]))


def _known_paper() -> dict:
    """A ready paper whose authors and year are known."""
    paper = ready_paper(sentences=2)
    with db.connection() as conn:
        conn.execute("UPDATE papers SET authors = %s, year = 2020 WHERE id = %s",
                     (Jsonb([{"name": "Ann Smith"}]), paper["id"]))
    return paper


def _bib(fakes, pid: str) -> str:
    with db.connection() as conn:
        return fakes.docs.read_text(conn, refs.P.file_by_path(conn, pid, refs.BIB_PATH)["id"])


def test_an_edited_entry_is_in_sqa_refs_bib_and_survives_regeneration(temp_db, fakes):
    paper = ready_paper(sentences=2)
    pid, who = _project_with(paper)
    with db.connection() as conn:
        before = paper_bib.get(conn, who, str(paper["id"]))
        assert before["mode"] == "managed"
        assert before["text"] in _bib(fakes, pid)  # exactly the block of the file
        saved = paper_bib.save(conn, who, str(paper["id"]), EDITED.format(key=before["key"]))
    assert saved["key"] == before["key"]
    assert "title = {{Attention} Is All You Need}" in saved["text"]  # inner braces kept
    assert saved["text"] in _bib(fakes, pid) and "@inproceedings{" in _bib(fakes, pid)
    with db.connection() as conn:
        conn.execute("UPDATE papers SET title = 'Something else entirely' WHERE id = %s", (paper["id"],))
        refs.regenerate(conn, pid)
    assert saved["text"] in _bib(fakes, pid) and "Something else" not in _bib(fakes, pid)


def test_the_first_entry_is_stored_once_and_later_metadata_leaves_it_alone(temp_db, fakes):
    paper = _known_paper()
    pid, who = _project_with(paper)
    with db.connection() as conn:
        first = paper_bib.get(conn, who, str(paper["id"]))["text"]
        conn.execute("UPDATE papers SET title = 'Something else entirely' WHERE id = %s", (paper["id"],))
        refs.regenerate(conn, pid)
        assert paper_bib.get(conn, who, str(paper["id"]))["text"] == first
    assert first in _bib(fakes, pid)


def test_the_first_entry_waits_for_the_lookup_and_has_its_details(temp_db, fakes):
    paper = _known_paper()
    pid, who = _project_with(paper)
    details = {"bib": {"type": "proceedings-article", "pages": "1-9", "publisher": "ACM"}}
    with db.connection() as conn:
        conn.execute("UPDATE project_papers SET entry = NULL WHERE project_id = %s", (pid,))
        job = jobs.enqueue("resolve_metadata", {"paper_id": str(paper["id"])}, conn=conn)
        refs.regenerate(conn, pid)
        stored = "SELECT entry FROM project_papers WHERE project_id = %s"
        assert conn.execute(stored, (pid,)).fetchone()["entry"] is None  # provisional only
        conn.execute("UPDATE papers SET venue = 'ICSE', metadata = %s WHERE id = %s",
                     (Jsonb({"crossref": details}), paper["id"]))
        conn.execute("UPDATE jobs SET status = 'done' WHERE id = %s", (job,))
        refs.regenerate(conn, pid)
        text = paper_bib.get(conn, who, str(paper["id"]))["text"]
    assert text.startswith("@inproceedings{") and "booktitle = {ICSE}" in text
    assert "pages = {1--9}" in text and "publisher = {ACM}" in text


def test_another_project_holding_the_same_paper_keeps_its_entry(temp_db, fakes):
    paper = ready_paper(sentences=2)
    pid, who = _project_with(paper)
    other_pid, other = _project_with(paper, clone=True)
    with db.connection() as conn:
        their_id = conn.execute("SELECT paper_id FROM project_papers WHERE project_id = %s",
                                (other_pid,)).fetchone()["paper_id"]
        theirs = paper_bib.get(conn, other, str(their_id))
        key = paper_bib.get(conn, who, str(paper["id"]))["key"]
        paper_bib.save(conn, who, str(paper["id"]), EDITED.format(key=key))
        assert paper_bib.get(conn, other, str(their_id)) == theirs
    assert "@inproceedings" not in _bib(fakes, other_pid)


def test_viewers_cannot_save_and_unknown_papers_are_not_found(temp_db, fakes):
    paper = ready_paper(sentences=2)
    pid, who = _project_with(paper)
    viewer = Who(project_id=pid, role="viewer", user_id=who.user_id)
    with db.connection() as conn:
        key = paper_bib.get(conn, viewer, str(paper["id"]))["key"]
        with pytest.raises(AccessError) as denied:
            paper_bib.save(conn, viewer, str(paper["id"]), EDITED.format(key=key))
        assert denied.value.status == 403
        with pytest.raises(AccessError) as missing:
            paper_bib.get(conn, who, str(uuid.uuid4()))
        assert missing.value.status == 404


@pytest.mark.parametrize(("text", "line", "words"), [
    ("@article{k1,\n  title = {unbalanced,\n  year = 2020\n}\n", 5, "end of file"),
    ("\n\n@article{k1\n  title = {A}}", 4, "comma"),
    ("@article{k1,\n  title = {A} year = {2020}}", 2, "unbalanced"),
    ("@article{k1,\n  title = {A},\n  Title = {B}}", 3, "twice"),
    ("@article{k1, title = {A}}\nstray words", 2, "outside"),
    ("@article{k1, title={A}}\n@misc{k2, title={B}}", None, "exactly one"),
    ("@article{, title = {A}}", 1, "key"),
])
def test_broken_entries_are_refused_with_their_line(text, line, words):
    with pytest.raises(bibtex.BibtexError) as err:
        bibtex.parse_one(text)
    assert err.value.line == line and words in str(err.value)
    assert str(err.value).startswith(f"Line {line}:") if line else True


def test_comments_around_the_entry_are_allowed():
    entry = bibtex.parse_one("% my note\n@Article{k1,\n  TITLE = \"A {B} c\",\n  year = 2020,\n}\n")
    assert (entry.key, entry.type, entry.fields) == ("k1", "article", {"title": "A {B} c", "year": "2020"})
