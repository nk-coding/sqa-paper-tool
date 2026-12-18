"""Guards for when automatic builds start (``builds.auto``, docs/develop/compile.md "Automatic builds"):
a change finished in one go builds at once (a paste or cut block in the editor, an agent's
replacement, an upload such as a diagram's exported PDF), typing waits only for a short quiet
period, and the builders are woken by ``NOTIFY autobuild`` instead of polling: between
notifications they sleep exactly until the next pending project falls due. The compile service is
faked; the worker loop is driven by calling ``auto.run_due()``."""
# ruff: noqa: F811

from __future__ import annotations

import asyncio
import threading
import time
from types import SimpleNamespace

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401
from ydocs_helpers import EDITOR

from sqa_papers import db
from sqa_papers.builds import auto, client
from sqa_papers.projects import textdocs
from sqa_papers.ydocs import rooms
from sqa_papers.ydocs.text import capture, load_doc

PDF = b"%PDF-1.5\n%%EOF\n"


@pytest.fixture
def compiles(monkeypatch) -> list[str]:
    """Project ids the fake compile service built. Typing never falls due here (long debounce)."""
    calls: list[str] = []

    def fake(project_id, engine, main, sources, timeout):
        calls.append(str(project_id))
        result = {"status": "success", "exit_code": 0, "duration_ms": 5, "latexmk_output": ""}
        return result, {"output.pdf": PDF}

    monkeypatch.setattr(client, "compile", fake)
    monkeypatch.setattr(auto, "DEBOUNCE", 60.0)
    monkeypatch.setattr(auto, "MAX_DELAY", 120.0)
    return calls


def _only(pid: str) -> None:
    """Leave other tests' projects out of the worker's view."""
    with db.connection() as conn:
        conn.execute("UPDATE projects SET autobuild_since = NULL WHERE id <> %s", (pid,))


def _run(pid: str) -> int:
    _only(pid)
    return auto.run_due()


def _settled(owner, user, pid: str) -> str:
    """Build the template once so later changes start from a settled project; returns main.tex's id."""
    file_id = files_by_path(owner, pid)["main.tex"]["id"]
    with db.connection() as conn:
        conn.execute("UPDATE projects SET autobuild_since = '-infinity' WHERE id = %s", (pid,))
    assert _run(pid) == 1
    return file_id


def _replace(user, file_id: str, text: str) -> None:
    with db.connection() as conn:
        textdocs.replace_text(conn, file_id, text, textdocs.make_actor("user", user_id=user["id"]))


async def _room_edit(file_id: str, change) -> None:
    """A browser's edit through the file's live room (the y-websocket path)."""
    room = rooms.Room(file_id)
    await room.load()
    doc, text = load_doc(room.doc.get_update())
    update = capture(doc, lambda: change(text))
    await room._client_update(SimpleNamespace(can_write=True, actor=EDITOR), update)


def test_a_paste_in_the_editor_builds_at_once_and_a_keystroke_waits(app, live_text, compiles):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    file_id = _settled(owner, user, pid)
    asyncio.run(_room_edit(file_id, lambda text: text.insert(0, "%")))
    assert _run(pid) == 0 and len(compiles) == 1  # typing: waits for its quiet period
    pasted = "We compare three generators on twelve projects.\n"
    asyncio.run(_room_edit(file_id, lambda text: text.insert(0, pasted)))
    assert _run(pid) == 1 and len(compiles) == 2  # a paste: built at once


def test_cutting_a_block_in_the_editor_builds_at_once(app, live_text, compiles):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    file_id = _settled(owner, user, pid)
    asyncio.run(_room_edit(file_id, lambda text: text.__delitem__(slice(0, 40))))
    assert _run(pid) == 1 and len(compiles) == 2


def test_an_agents_replacement_builds_at_once_and_a_one_letter_fix_waits(app, live_text, compiles):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    file_id = _settled(owner, user, pid)
    _replace(user, file_id, "\\documentclass{article}\\begin{document}A wombat.\\end{document}\n")
    assert _run(pid) == 1 and len(compiles) == 2
    _replace(user, file_id, "\\documentclass{article}\\begin{document}A wombats.\\end{document}\n")
    assert _run(pid) == 0 and len(compiles) == 2


def test_an_upload_such_as_a_diagram_export_builds_at_once(app, live_text, compiles):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    _settled(owner, user, pid)
    made = owner.post(f"/api/projects/{pid}/files", json={"path": "figures/map.tex", "content": "x"})
    assert made.status_code in (200, 201)
    assert _run(pid) == 1 and len(compiles) == 2


def test_a_builder_sleeps_exactly_until_typing_falls_due(app, live_text, compiles):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    file_id = _settled(owner, user, pid)
    _only(pid)
    assert auto.next_due_in() is None  # nothing pending: sleep until notified
    asyncio.run(_room_edit(file_id, lambda text: text.insert(0, "%")))
    _only(pid)
    assert 55.0 < auto.next_due_in() <= 60.0  # the debounce of this test
    asyncio.run(_room_edit(file_id, lambda text: text.insert(0, "% a whole pasted line\n")))
    _only(pid)
    assert auto.next_due_in() == 0.0


def test_a_change_wakes_the_builders_without_polling(app, live_text, compiles, monkeypatch):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    file_id = files_by_path(owner, pid)["main.tex"]["id"]
    monkeypatch.setattr(auto, "IDLE_POLL", 0.2)  # lets the listener notice the stop quickly
    waker = auto._Waker()
    monkeypatch.setattr(auto, "_waker", waker)
    stop = threading.Event()
    listener = threading.Thread(target=auto._listen, args=(stop,), daemon=True)
    listener.start()
    try:
        deadline = time.monotonic() + 5
        while waker.generation() == 0 and time.monotonic() < deadline:  # the first LISTEN rings once
            time.sleep(0.02)
        before = waker.generation()
        asyncio.run(_room_edit(file_id, lambda text: text.insert(0, "%")))
        assert waker.wait(before, 2.0), "no builder was woken by the change"
        with db.connection() as conn:  # the claim clears the mark and wakes nobody
            conn.execute("UPDATE projects SET autobuild_since = NULL WHERE id = %s", (pid,))
        quiet = waker.generation()
        assert not waker.wait(quiet, 0.5)
    finally:
        stop.set()
        listener.join(5)


def _pending(pid: str) -> bool:
    with db.connection() as conn:
        return conn.execute("SELECT autobuild_since IS NOT NULL AS p FROM projects WHERE id = %s",
                            (pid,)).fetchone()["p"]


def test_a_live_diagram_edit_waits_for_its_pdf_and_an_agents_one_builds(app, live_text, compiles):
    owner, user, project = owner_with_project(app)
    pid = project["id"]
    _settled(owner, user, pid)
    made = owner.post(f"/api/projects/{pid}/files",
                      json={"path": "figures/flow.hyl", "content": "diagram {}\n"})
    assert made.status_code in (200, 201)
    assert _run(pid) == 1  # a new file is structural: built at once
    hyl = files_by_path(owner, pid)["figures/flow.hyl"]["id"]
    asyncio.run(_room_edit(hyl, lambda text: text.insert(0, "// a whole pasted comment line\n")))
    assert not _pending(pid)  # the editing browser uploads the PDF; that upload builds
    _replace(user, hyl, "// an agent rewrote the diagram\ndiagram {}\n")
    assert _pending(pid)  # no browser exports it: the build event lets one sweep it
