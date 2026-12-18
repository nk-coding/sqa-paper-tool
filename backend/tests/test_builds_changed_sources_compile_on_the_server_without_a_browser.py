"""Guards for automatic builds (``builds.auto``, docs/develop/compile.md "Automatic builds"): a change
of a project's sources produces a build on the server without any client; typing is debounced (a
burst of keystrokes gives one build, continuous typing still builds after the maximum delay), while
finished changes build at once (guarded in
``test_builds_a_finished_change_builds_at_once_and_typing_waits_briefly``); unchanged sources,
``auto_compile: false`` and projects without a manuscript produce none; opening a stale project
(reading its build list, view links included) makes the build due at once, a fresh one triggers
nothing; parallel auto-builders (threads here, processes in production) claim a project once. The
worker loop is driven by calling ``auto.run_due()``; the compile service is faked."""
# ruff: noqa: F811

from __future__ import annotations

import threading
import time

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import files_by_path, live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers import db
from sqa_papers.builds import auto, client, service
from sqa_papers.projects import textdocs

PDF = b"%PDF-1.5\n%%EOF\n"
QUIET = 0.3  # the debounce used here (seconds)


@pytest.fixture
def compiles(monkeypatch) -> list[str]:
    """Project ids the fake compile service was asked to build; short debounce."""
    calls: list[str] = []

    def fake(project_id, engine, main, sources, timeout):
        calls.append(str(project_id))
        result = {"status": "success", "exit_code": 0, "duration_ms": 5, "latexmk_output": ""}
        return result, {"output.pdf": PDF}

    monkeypatch.setattr(client, "compile", fake)
    monkeypatch.setattr(auto, "DEBOUNCE", QUIET)
    monkeypatch.setattr(auto, "MAX_DELAY", 60.0)
    return calls


def _run(pid: str) -> int:
    """One pass of the worker loop over this project only (other tests' projects stay untouched)."""
    with db.connection() as conn:
        conn.execute("UPDATE projects SET autobuild_since = NULL WHERE id <> %s", (pid,))
    return auto.run_due()


def _builds(pid: str) -> list[dict]:
    with db.connection() as conn:
        return conn.execute("SELECT number, status, started_by FROM project_builds WHERE project_id = %s"
                            " ORDER BY number", (pid,)).fetchall()


def _edit(user, pid: str, owner, text: str) -> None:
    """A live text edit of main.tex, as the editor or a token agent makes it (``ydocs`` append)."""
    file_id = files_by_path(owner, pid)["main.tex"]["id"]
    with db.connection() as conn:
        textdocs.replace_text(conn, file_id, text, textdocs.make_actor("user", user_id=user["id"]))


def test_a_source_change_produces_a_build_without_any_client(app, live_text, compiles):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    time.sleep(QUIET + 0.1)
    assert _run(pid) == 1 and compiles == [pid]  # the template's files
    _edit(user, pid, owner, "\\documentclass{article}\\begin{document}Hi\\end{document}\n")
    time.sleep(QUIET + 0.1)
    assert _run(pid) == 1 and len(compiles) == 2
    builds = _builds(pid)
    assert [b["number"] for b in builds] == [1, 2] and all(b["started_by"] is None for b in builds)
    latest = owner.get(f"/api/projects/{pid}/builds/latest").json()
    assert latest["status"] == "success" and latest["pdf_url"]


def test_unchanged_sources_produce_no_new_build(app, live_text, compiles):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    time.sleep(QUIET + 0.1)
    assert _run(pid) == 1
    assert _run(pid) == 0  # nothing pending
    patched = owner.patch(f"/api/projects/{pid}", json={"settings": {"auto_compile": True}})
    assert patched.status_code == 200  # switching it on asks for a build ...
    time.sleep(QUIET + 0.1)
    _run(pid)
    assert len(compiles) == 1 and len(_builds(pid)) == 1  # ... which reuses the identical one


def test_auto_compile_off_produces_no_build(app, live_text, compiles):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    assert owner.patch(f"/api/projects/{pid}", json={"settings": {"auto_compile": False}}).status_code == 200
    _edit(user, pid, owner, "changed\n")
    time.sleep(QUIET + 0.1)
    assert _run(pid) == 0 and compiles == [] and _builds(pid) == []
    with db.connection() as conn:
        assert not auto.request_if_stale(conn, pid)


def test_a_project_without_manuscript_produces_no_build(app, live_text, compiles):
    owner, _, _ = owner_with_project(app)
    made = owner.post("/api/projects", json={"title": "Survey", "template": "article", "manuscript": False})
    pid = made.json()["id"]
    with db.connection() as conn:
        conn.execute(f"UPDATE projects SET {auto.SOURCES_CHANGED} WHERE id = %s", (pid,))
        assert not auto.request_if_stale(conn, pid)
    time.sleep(QUIET + 0.1)
    assert _run(pid) == 0 and compiles == [] and _builds(pid) == []


def _start_typing(user, pid: str, owner) -> None:
    """Replace the template (a big edit: built at once), so the next one-character edits are typing."""
    _edit(user, pid, owner, "typing\n")
    assert _run(pid) == 1


def test_a_burst_of_edits_yields_one_build(app, live_text, compiles):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    _start_typing(user, pid, owner)
    compiles.clear()
    for i in range(1, 6):
        _edit(user, pid, owner, "typing" + "x" * i + "\n")
        assert _run(pid) == 0  # still typing
        time.sleep(QUIET / 3)
    time.sleep(QUIET + 0.1)
    assert _run(pid) == 1 and compiles == [pid]
    assert _run(pid) == 0 and len(_builds(pid)) == 2  # the settled start, then one for the burst


def test_continuous_edits_still_build_after_the_maximum_delay(app, live_text, compiles, monkeypatch):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    _start_typing(user, pid, owner)
    compiles.clear()
    monkeypatch.setattr(auto, "MAX_DELAY", 2 * QUIET)
    deadline = time.monotonic() + 6 * QUIET
    i = 1
    while not compiles and time.monotonic() < deadline:
        _edit(user, pid, owner, "typing" + "x" * i + "\n")
        _run(pid)
        i += 1
        time.sleep(QUIET / 4)  # never quiet for the debounce
    assert compiles == [pid]


def test_opening_a_stale_project_builds_at_once_and_a_fresh_one_triggers_nothing(app, live_text, compiles,
                                                                                   monkeypatch):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    monkeypatch.setattr(auto, "DEBOUNCE", 60.0)  # only "due now" marks are picked up
    monkeypatch.setattr(service, "VIEWER_MIN_INTERVAL", 0)  # no cooldown hides staleness
    with db.connection() as conn:  # e.g. a project from before automatic builds: never built
        conn.execute("UPDATE projects SET autobuild_since = NULL WHERE id = %s", (pid,))
    guest = TestClient(app)
    token = share_link(owner, pid, "viewer")["token"]
    assert guest.get(f"/api/projects/{pid}/builds", params={"share": token}).json() == []
    assert compiles == []  # the request itself compiles nothing ...
    assert _run(pid) == 1 and compiles == [pid]  # ... the worker does
    assert len(guest.get(f"/api/projects/{pid}/builds", params={"share": token}).json()) == 1
    assert _run(pid) == 0 and len(compiles) == 1


def test_parallel_auto_builders_claim_a_project_once(app, live_text, compiles):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    time.sleep(QUIET + 0.1)
    _run(pid)  # the template's build
    owner.post(f"/api/projects/{pid}/files", json={"path": "notes.txt", "content": "x"})
    time.sleep(QUIET + 0.1)
    with db.connection() as conn:
        conn.execute("UPDATE projects SET autobuild_since = NULL WHERE id <> %s", (pid,))
    results: list[int] = []
    threads = [threading.Thread(target=lambda: results.append(auto.run_due())) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert sorted(results) == [0, 0, 0, 1] and compiles == [pid, pid]
