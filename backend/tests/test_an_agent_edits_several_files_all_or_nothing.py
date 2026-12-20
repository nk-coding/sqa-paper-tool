"""Guard: ``edit_project_files`` applies several exact find/replace edits across files in one call, all
or none. Every ``find`` is looked up in its file as it is before the call and must occur exactly once;
edits of one file must not overlap; a wrong ``expected_sha256`` refuses. On any refusal nothing is
written (the error names the edit), and a claim on an edited sentence stays attached."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import SENTENCE, setup_project, tool
from writing_fakes import fakes  # noqa: F401


def _text(s) -> str:
    return tool(s["token"], "read_project_file", path="main.tex").json()["text"]


def _setup(app, fakes) -> dict:
    s = setup_project(app, fakes)
    created = tool(s["token"], "write_project_file", path="intro.tex", content="Intro one. Intro two.\n")
    assert created.status_code == 200, created.text
    return s


def test_edits_across_files_land_together_and_claims_stay(app, fakes):
    s = _setup(app, fakes)
    cid = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
               evidence=[f"{s['paper']['ref']}#s:2"]).json()["claim"]
    out = tool(s["token"], "edit_project_files", edits=[
        {"path": "main.tex", "find": "prior work reported", "replace": "prior work found"},
        {"path": "intro.tex", "find": "Intro one.", "replace": "First."},
        {"path": "intro.tex", "find": "Intro two.", "replace": "Second."},
    ])
    assert out.status_code == 200, out.text
    assert out.json()["edits"] == 3 and [f["edits"] for f in out.json()["files"]] == [1, 2]
    assert "prior work found" in _text(s)
    assert tool(s["token"], "read_project_file", path="intro.tex").json()["text"].startswith("First. Second.")
    claim = s["member"].get(f"/api/projects/{s['pid']}/claims").json()[0]
    assert claim["id"] == cid and "prior work found" in claim["anchor"]["quote"]


def test_one_bad_edit_changes_nothing(app, fakes):
    s = _setup(app, fakes)
    before = _text(s)
    for edits, code in [
        ([{"path": "main.tex", "find": "prior work reported", "replace": "x"},
          {"path": "intro.tex", "find": "not there", "replace": "y"}], "no_match"),
        ([{"path": "intro.tex", "find": "Intro", "replace": "y"}], "ambiguous"),
        ([{"path": "intro.tex", "find": "Intro one.", "replace": "a"},
          {"path": "intro.tex", "find": "one. Intro", "replace": "b"}], "overlap"),
    ]:
        out = tool(s["token"], "edit_project_files", edits=edits)
        assert out.status_code == 409 and out.json()["code"] == code, out.text
        assert "nothing was changed" in out.json()["detail"]
    assert _text(s) == before
    stale = tool(s["token"], "edit_project_files", expected_sha256={"main.tex": "0" * 64},
                 edits=[{"path": "main.tex", "find": "prior work reported", "replace": "x"}])
    assert stale.status_code == 409 and _text(s) == before
