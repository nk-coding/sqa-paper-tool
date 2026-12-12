"""Guards for compile targets (docs/develop/compile.md "Compile targets"): besides the project's main
file, any ``.tex`` root document (with ``\\documentclass``) compiles on request
(``POST …/compile {"main_path"}``) in its own warm directory; unsafe, missing, non-``.tex`` or
non-root targets are refused; the newest build and the reuse of identical sources are per target
(``GET …/builds?main=``); automatic builds cover the main file plus the targets compiled or viewed
within ``ACTIVE_HOURS``. The compile service is faked."""
# ruff: noqa: F811

from __future__ import annotations

import time

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import live_text, owner_with_project  # noqa: F401

from sqa_papers import db
from sqa_papers.builds import auto, client

PDF = b"%PDF-1.5\n%%EOF\n"
DRAFT = "\\documentclass{article}\n\\begin{document}Draft\\end{document}\n"


@pytest.fixture
def compiles(monkeypatch) -> list[tuple[str, str]]:
    """``(warm directory, main file)`` of every compile the fake service ran."""
    calls: list[tuple[str, str]] = []

    def fake(project_id, engine, main, sources, timeout):
        calls.append((str(project_id), main))
        result = {"status": "success", "exit_code": 0, "duration_ms": 5, "latexmk_output": ""}
        return result, {"output.pdf": PDF}

    monkeypatch.setattr(client, "compile", fake)
    monkeypatch.setattr(auto, "DEBOUNCE", 0.2)
    return calls


def _project_with_draft(app):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    for path, content in (("draft.tex", DRAFT), ("part.tex", "Just a part.\n"), ("notes.txt", "x")):
        made = owner.post(f"/api/projects/{pid}/files", json={"path": path, "content": content})
        assert made.status_code < 300, made.text
    return owner, user, pid


def _compile(owner, pid: str, main: str | None = None):
    return owner.post(f"/api/projects/{pid}/compile", json={"main_path": main} if main else {})


def test_a_second_root_document_compiles_in_its_own_warm_directory(app, live_text, compiles):
    owner, _, pid = _project_with_draft(app)
    targets = owner.get(f"/api/projects/{pid}/compile-targets").json()
    assert targets == [{"path": "main.tex", "main": True}, {"path": "draft.tex", "main": False}]
    build = _compile(owner, pid, "draft.tex")
    assert build.status_code == 200, build.text
    assert build.json()["main_path"] == "draft.tex" and build.json()["pdf_url"]
    warm, main = compiles[-1]
    assert main == "draft.tex" and warm.startswith(f"{pid}-") and len(warm) <= 64
    _compile(owner, pid)
    assert compiles[-1] == (pid, "main.tex")


@pytest.mark.parametrize("target, code", [
    ("../draft.tex", "invalid_main_file"), ("/etc/passwd.tex", "invalid_main_file"),
    ("notes.txt", "invalid_main_file"), ("missing.tex", "no_main_file"),
    ("part.tex", "not_a_root_document"), ("-x.tex", "invalid_main_file"),
])
def test_unsafe_missing_or_non_root_targets_are_refused(app, live_text, compiles, target, code):
    owner, _, pid = _project_with_draft(app)
    refused = _compile(owner, pid, target)
    assert refused.status_code == 422 and refused.json()["code"] == code, refused.text
    assert compiles == []


def test_latest_build_and_reuse_are_per_target(app, live_text, compiles):
    owner, _, pid = _project_with_draft(app)
    main1 = _compile(owner, pid).json()
    draft1 = _compile(owner, pid, "draft.tex").json()
    assert _compile(owner, pid).json()["number"] == main1["number"]  # not the newer draft build
    assert _compile(owner, pid, "draft.tex").json()["number"] == draft1["number"]
    assert len(compiles) == 2
    listed = owner.get(f"/api/projects/{pid}/builds", params={"main": "draft.tex"}).json()
    assert [b["number"] for b in listed] == [draft1["number"]]
    everything = owner.get(f"/api/projects/{pid}/builds").json()
    assert [b["main_path"] for b in everything] == ["draft.tex", "main.tex"]


def test_automatic_builds_cover_the_main_file_and_active_targets_only(app, live_text, compiles):
    owner, _, pid = _project_with_draft(app)
    _compile(owner, pid, "draft.tex")  # draft.tex becomes an active target
    with db.connection() as conn:
        conn.execute("INSERT INTO project_build_targets (project_id, main_path, requested_at)"
                     " VALUES (%s, 'old.tex', now() - interval '25 hours')", (pid,))
    owner.post(f"/api/projects/{pid}/files", json={"path": "more.txt", "content": "y"})
    time.sleep(0.3)
    with db.connection() as conn:
        conn.execute("UPDATE projects SET autobuild_since = NULL WHERE id <> %s", (pid,))
    compiles.clear()
    assert auto.run_due() == 2
    assert sorted(main for _, main in compiles) == ["draft.tex", "main.tex"]
