"""Guard: *Move to Literature* imports a .bib's papers under the keys the text cites. Entries leave the
file only when every document loading it loads sqa-refs.bib too, which the tool adds only when told to;
websites, duplicates and entries whose move would change a citation stay. Deleting a .bib hands its cited
keys to the project's papers."""
# ruff: noqa: F811  (fixtures are imported and used as arguments)

import uuid

import pytest
from db_fixtures import temp_db  # noqa: F401
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import bibtex, db
from sqa_papers.access.common import AccessError
from sqa_papers.auth import users
from sqa_papers.writing import bib_move, refs
from sqa_papers.writing.project import Who

BIB = """% my refs
@article{smith, title = {{BERT} for Testing}, author = {Smith, Ann}, year = 2020, pages = {1--9}}

@inproceedings{doe, title = {Mutation Analysis}, author = {Doe, Jo}, crossref = {conf}}

@online{site, title = {A site}, url = {https://example.org}}

@proceedings{conf, title = {Proc. of Tests}, year = 2021}
"""
TEX = "\\documentclass{article}\nA \\cite{smith} B \\cite{doe,site}.\n%s\n"


@pytest.fixture
def project(temp_db, fakes):
    owner = users.create_user(f"w{uuid.uuid4().hex[:8]}", "password123")
    return Who(project_id=make_project(owner), role="owner", user_id=str(owner["id"]))


def _file(fakes, who: Who, path: str, text: str) -> str:
    row = add_file(fakes, who.project_id, path, text)
    return str(row["id"] if isinstance(row, dict) else row)


def _text(fakes, who: Who, path: str) -> str:
    with db.connection() as conn:
        return fakes.docs.read_text(conn, refs.P.file_by_path(conn, who.project_id, path)["id"])


def _undefined(who: Who) -> list[str]:
    with db.connection() as conn:
        return [u["key"] for u in refs.unresolved(conn, who.project_id)]


def _move(who: Who, file_id: str, **kw) -> dict:
    with db.connection() as conn:
        return bib_move.move(conn, who, file_id, **kw)


def test_without_consent_papers_are_copied_and_the_files_stay_as_they_are(project, fakes):
    bib = _file(fakes, project, "refs.bib", BIB)
    _file(fakes, project, "main.tex", TEX % "\\bibliography{refs}")
    with db.connection() as conn:
        plan = bib_move.plan(conn, project, bib)
    assert plan["asks"] and plan["loads"] == [
        {"path": "main.tex", "line": 3, "command": "bibliography", "managed": False}]
    assert {r["key"]: r["other"] for r in plan["rows"]} == {
        "smith": False, "doe": False, "site": True, "conf": True}
    out = _move(project, bib)
    assert out["copied_only"] and out["added"] == 2 and not out["moved"]
    assert _text(fakes, project, "refs.bib") == BIB and "sqa-refs" not in _text(fakes, project, "main.tex")
    assert _undefined(project) == []


def test_with_consent_papers_leave_the_file_under_their_keys(project, fakes):
    bib = _file(fakes, project, "refs.bib", BIB)
    _file(fakes, project, "main.tex", TEX % "\\bibliography{refs}")
    with db.connection() as conn:
        refs.entries(conn, project.project_id)  # the keys are recorded as the user's
    out = _move(project, bib, add_to_bibliography=True)
    assert sorted(out["moved"]) == ["doe", "smith"] and out["changed"] == ["refs.bib", "main.tex"]
    assert "\\bibliography{sqa-refs,refs}" in _text(fakes, project, "main.tex")
    left = _text(fakes, project, "refs.bib")
    assert [e.key for e in bibtex.parse_entries(left)] == ["site", "conf"] and left.startswith("% my refs")
    managed = _text(fakes, project, refs.BIB_PATH)
    assert "@article{smith," in managed and "title = {{BERT} for Testing}" in managed
    assert "booktitle = {Proc. of Tests}" in managed  # inherited: the parent stayed behind
    assert _undefined(project) == []


@pytest.mark.parametrize(("command", "after"), [
    ("\\bibliography{refs}", "\\bibliography{sqa-refs}"),
    ("\\bibliography{refs,more}", "\\bibliography{sqa-refs,more}"),
    ("\\addbibresource{refs.bib}", "\\addbibresource{sqa-refs.bib}"),
])
def test_an_emptied_file_is_no_longer_loaded(project, fakes, command, after):
    bib = _file(fakes, project, "refs.bib", BIB.split("@inproceedings")[0])
    _file(fakes, project, "main.tex", TEX % command)
    out = _move(project, bib, add_to_bibliography=True)
    assert out["emptied"] and after in _text(fakes, project, "main.tex")
    assert _text(fakes, project, "refs.bib") == "% my refs\n"  # kept: deleting it is the user's call


def test_biblatex_gets_its_own_command_and_a_loaded_sqa_refs_needs_no_question(project, fakes):
    bib = _file(fakes, project, "lit/refs.bib", BIB)
    _file(fakes, project, "main.tex", TEX % "\\addbibresource{lit/refs.bib}")
    _move(project, bib, keys=["smith"], add_to_bibliography=True)
    both = "\\addbibresource{sqa-refs.bib}\n\\addbibresource{lit/refs.bib}"
    assert both in _text(fakes, project, "main.tex")
    with db.connection() as conn:
        assert not bib_move.plan(conn, project, bib)["asks"]
    assert _move(project, bib)["moved"] == ["doe"]


def test_a_file_no_document_loads_keeps_its_entries(project, fakes):
    bib = _file(fakes, project, "refs.bib", BIB)
    _file(fakes, project, "main.tex", TEX % "% \\bibliography{refs}")
    out = _move(project, bib, add_to_bibliography=True)
    assert out["copied_only"] and out["added"] == 2 and _text(fakes, project, "refs.bib") == BIB


def test_entries_whose_move_would_change_a_citation_stay(project, fakes):
    twins = ("@article{a1, title = {A Long Study}, author = {A B}, year = 2001, doi = {10.1145/3377811}}\n"
             "@article{a2, title = {A Long Study}, author = {A B}, year = 2001, doi = {10.1145/3377811}}\n"
             "@article{d, title = {One Thing About Testing}, author = {A B}, year = 2001}\n"
             "@article{d, title = {Another Thing About Testing}, author = {A B}, year = 2002}\n")
    bib = _file(fakes, project, "refs.bib", twins)
    _file(fakes, project, "main.tex", "\\cite{a1,a2,d}\n\\bibliography{refs}\n")
    out = _move(project, bib, add_to_bibliography=True)
    assert out["moved"] == ["a1"]
    assert {k["key"]: k["reason"] for k in out["kept"]} == {
        "a2": "cited_under_other_key", "d": "duplicate_key"}
    assert _undefined(project) == []


def test_papers_copied_before_are_recognised_by_title_and_year(project, fakes):
    known = "@article{%s, title = {Mutation Testing in Practice}, author = {A B}, year = %s}\n"
    bib = _file(fakes, project, "refs.bib", known % ("m", 2001) + known % ("later", 2015))
    assert _move(project, bib, keys=["m"])["created"] == 1
    with db.connection() as conn:
        rows = {r["key"]: r["match"] for r in bib_move.plan(conn, project, bib)["rows"]}
    assert rows == {"m": "existing", "later": "ambiguous"}


def test_works_that_share_title_and_year_but_not_the_doi_stay_two_papers(project, fakes):
    same = "@article{%s, title = {Mutation Testing Again}, author = {A B}, year = 2001, doi = {10.1145/%s}}\n"
    bib = _file(fakes, project, "refs.bib", same % ("conf", "3377811") + same % ("journal", "3377999"))
    _file(fakes, project, "main.tex", "\\cite{conf,journal}\n\\bibliography{refs}\n")
    out = _move(project, bib, add_to_bibliography=True)
    assert out["created"] == 2 and sorted(out["moved"]) == ["conf", "journal"]
    assert _undefined(project) == []


def test_an_entry_that_may_be_a_known_paper_is_left_to_the_user(project, fakes):
    known = "@article{k, title = {Mutation Testing for Python}, author = {A B}, year = 2001}\n"
    bib = _file(fakes, project, "refs.bib", known.replace("{k,", "{m,").replace(" for Python", " Python"))
    with db.connection() as conn:
        bibtex.commit(conn, project.project_id, known, user_id=project.user_id)
    assert _move(project, bib)["kept"] == [{"key": "m", "reason": "no_match"}]
    assert _move(project, bib, keys=["m"])["created"] == 1


def test_a_deleted_bib_hands_its_cited_keys_over(project, fakes):
    bib = _file(fakes, project, "refs.bib", BIB)
    _file(fakes, project, "main.tex", TEX % "\\bibliography{refs}")
    with db.connection() as conn:
        refs.entries(conn, project.project_id)
        bibtex.commit(conn, project.project_id, BIB, user_id=project.user_id)
        refs.entries(conn, project.project_id)
        conn.execute("DELETE FROM project_files WHERE id = %s", (bib,))
    assert _undefined(project) == ["site"]


def test_viewers_and_guests_cannot_move(project, fakes):
    bib = _file(fakes, project, "refs.bib", BIB)
    for who in (Who(project_id=project.project_id, role="viewer", user_id=project.user_id),
                Who(project_id=project.project_id, role="editor", share_link_id=str(uuid.uuid4()))):
        with pytest.raises(AccessError) as denied:
            _move(who, bib)
        assert denied.value.status == 403
