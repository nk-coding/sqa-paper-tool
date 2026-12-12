"""Guard (docs/develop/live-editing.md "Never waits on a compile"): while a compile of a project runs,
opening it (the build list's ``request_if_stale``), joining a file's live room (``Room.load``) and
persisting an edit (the room's ``_append``, which also marks the project's sources changed) finish
promptly. Automatic builds (the worker's claim) and requested ones (browser, agents) hold no
transaction, row lock or advisory lock across the call to the compile service; a second compile
request waits by polling, not on a lock. The compile service is faked and held until the end."""
# ruff: noqa: F811

from __future__ import annotations

import asyncio
import threading

from db_fixtures import temp_db  # noqa: F401
from ydocs_helpers import EDITOR, new_project, new_text_file, read

from sqa_papers import db
from sqa_papers.builds import auto, client, service
from sqa_papers.ydocs import rooms
from sqa_papers.ydocs.text import capture, load_doc

MAIN = "\\documentclass{article}\n\\begin{document}\nA wombat digs.\n\\end{document}\n"
PROMPT = 2.0   # seconds an open or an append may take while the compile runs
HOLD = 15.0    # the fake compile runs until released (at most this long)


class SlowCompiler:
    """``client.compile`` that signals its start and returns only once released."""

    def __init__(self) -> None:
        self.started, self.release = threading.Event(), threading.Event()

    def __call__(self, project_id, engine, main, sources, timeout):
        self.started.set()
        self.release.wait(HOLD)
        return {"status": "success", "exit_code": 0, "duration_ms": 5, "latexmk_output": ""}, \
            {"output.pdf": b"%PDF-1.5\n%%EOF\n"}


def _due(project_id: str) -> None:
    """Sources changed a while ago: the worker's next pass claims the project."""
    with db.connection() as conn:
        conn.execute("UPDATE projects SET sources_changed_at = now() - interval '1 minute',"
                     " autobuild_since = now() - interval '1 minute' WHERE id = %s", (project_id,))


def _open_project(project_id: str) -> None:
    with db.connection() as conn:
        auto.request_if_stale(conn, project_id)


async def _open_join_and_edit(project_id: str, file_id: str) -> None:
    """A browser opening the project and the file: the build list marks a stale target, the room
    loads, then one client edit is persisted."""
    await asyncio.wait_for(asyncio.to_thread(_open_project, project_id), PROMPT)
    room = rooms.Room(file_id)
    await asyncio.wait_for(room.load(), PROMPT)
    doc, text = load_doc(room.doc.get_update())
    update = capture(doc, lambda: text.insert(len(str(text).encode("utf-8")), "Digging on."))
    await asyncio.wait_for(asyncio.to_thread(rooms._append, file_id, update, EDITOR), PROMPT)


def test_joining_and_editing_a_document_never_waits_for_a_running_compile(temp_db, monkeypatch):
    compiler = SlowCompiler()
    monkeypatch.setattr(client, "compile", compiler)
    project = new_project()
    pid = str(project["id"])
    file_id = new_text_file(project, MAIN, path="main.tex")
    _due(pid)

    worker = threading.Thread(target=auto.run_due, daemon=True)  # the automatic build
    requested = threading.Thread(target=service.compile, args=(db.connection, pid, auto.SYSTEM),
                                 daemon=True)                    # a browser's compile meanwhile
    worker.start()
    try:
        assert compiler.started.wait(10), "the automatic build never reached the compile service"
        requested.start()
        asyncio.run(_open_join_and_edit(pid, file_id))
        assert not compiler.release.is_set() and worker.is_alive()  # all of it while TeX "ran"
    finally:
        compiler.release.set()
        worker.join(HOLD)
        requested.join(HOLD)

    assert read(file_id).endswith("Digging on.")
    with db.connection() as conn:
        rows = conn.execute("SELECT status FROM project_builds WHERE project_id = %s", (pid,)).fetchall()
    # The requested compile waited for the running build (polling), then built the edited sources.
    assert rows and {r["status"] for r in rows} == {"success"}
