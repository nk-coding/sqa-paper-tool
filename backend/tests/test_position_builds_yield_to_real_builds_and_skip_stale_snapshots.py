"""Guards for the position-build queue (builds/positions.py) and the compile service's background slot
(compiler/sqa_compiler/server.py ``Slots``): a position build runs in the background after its build,
never takes the last free compile slot (the service declines, the build stays pending and is retried),
is dropped when a newer build of the same document has a PDF or the sources changed since the build,
and is off with ``PDF_POSITIONS=false`` or the project setting ``pdf_positions: false``. The compile
service is faked."""
# ruff: noqa: F811

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from db_fixtures import app, override, temp_db  # noqa: F401
from positions_fakes import FakeCompiler, project_with_thread
from test_projects_support import live_text, owner_with_project  # noqa: F401

from sqa_papers import db
from sqa_papers.builds import client, positions

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "compiler"))

from sqa_compiler import server  # noqa: E402


@pytest.fixture
def fake(monkeypatch) -> FakeCompiler:
    compiler = FakeCompiler()
    monkeypatch.setattr(client, "compile", compiler)
    monkeypatch.setattr(positions, "DEBOUNCE", 0)
    return compiler


def _project(app):
    owner, _, project = owner_with_project(app)
    intro, _ = project_with_thread(owner, project["id"])
    return owner, project["id"], intro


def _edit(owner, pid: str, intro: str, extra: str) -> None:
    text = owner.get(f"/api/projects/{pid}/files/{intro}/raw").text + extra
    assert owner.post(f"/api/projects/{pid}/files/upload", data={"path": "sections/introduction.tex"},
                      files={"file": ("introduction.tex", text.encode())}).status_code < 300


def _status(owner, build: dict) -> dict:
    return owner.get(build["positions_url"]).json()


def test_a_declined_position_build_stays_pending_and_is_retried(app, live_text, fake):
    fake.busy = 1
    owner, pid, _ = _project(app)
    build = owner.post(f"/api/projects/{pid}/compile").json()
    assert positions.run_due() == 0 and _status(owner, build)["status"] == "pending"
    assert positions.run_due() == 1 and _status(owner, build)["status"] == "ready"
    assert [bg for _, bg in fake.calls] == [False, True, True]


def test_a_superseded_or_changed_snapshot_gives_unavailable(app, live_text, fake):
    owner, pid, intro = _project(app)
    first = owner.post(f"/api/projects/{pid}/compile").json()
    _edit(owner, pid, intro, "More words.\n")
    second = owner.post(f"/api/projects/{pid}/compile").json()
    _edit(owner, pid, intro, "Even more.\n")
    assert positions.run_due() == 1  # the first is superseded without a compile
    assert "superseded" in _status(owner, first)["reason"]
    assert "sources changed" in _status(owner, second)["reason"]
    assert [bg for _, bg in fake.calls] == [False, False]


def test_position_builds_wait_while_a_build_of_the_project_runs(app, live_text, fake):
    owner, pid, _ = _project(app)
    build = owner.post(f"/api/projects/{pid}/compile").json()
    with db.connection() as conn:
        conn.execute("INSERT INTO project_builds (project_id, number, status, engine, main_path)"
                     " VALUES (%s, 99, 'running', 'pdflatex', 'other.tex')", (pid,))
    assert positions.claim() is None and _status(owner, build)["status"] == "pending"


def test_the_env_switch_and_the_project_setting_turn_position_builds_off(app, live_text, fake):
    owner, pid, intro = _project(app)
    with override(pdf_positions=False):
        off = owner.post(f"/api/projects/{pid}/compile").json()
    assert off["positions"] == "unavailable" and "PDF_POSITIONS" in _status(owner, off)["reason"]
    assert owner.patch(f"/api/projects/{pid}", json={"settings": {"pdf_positions": False}}).status_code < 300
    _edit(owner, pid, intro, "Changed.\n")
    build = owner.post(f"/api/projects/{pid}/compile").json()
    assert positions.run_due() == 1
    assert "switched off for this project" in _status(owner, build)["reason"]
    assert [bg for _, bg in fake.calls] == [False, False]


def test_a_background_compile_never_takes_the_last_free_slot():
    slots = server.Slots(2)
    with slots.take():
        with pytest.raises(server.Busy):
            with slots.take(background=True):
                pass
    with slots.take(background=True):
        with pytest.raises(server.Busy):  # one background run at a time
            with slots.take(background=True):
                pass
        with slots.take():  # an ordinary build still gets the other slot at once
            pass
    single = server.Slots(1)
    with single.take(background=True):  # an idle single-slot service runs it
        pass
    assert server.Service.limits.__defaults__ == (False,)
