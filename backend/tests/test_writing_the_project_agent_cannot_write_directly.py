"""Guard: the in-platform project agent has no tool that writes project text; ``propose_edit``
only creates a pending suggestion (and announces it on the chat stream)."""
# ruff: noqa: F811

import json
import uuid

from db_fixtures import app, ready_paper, signed_in, temp_db  # noqa: F401
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.auth import users
from sqa_papers.chat import engine
from sqa_papers.chat import scope as S
from sqa_papers.chat.project_tools import PROJECT_TOOLS, tool_names
from sqa_papers.chat.tools import SCHEMAS, ToolContext, dispatch

TEXT = "We use transformers. They are fast.\n"
WRITERS = {"write_project_file", "edit_project_file", "replace_text", "apply_edits", "write_file"}


def _ctx(owner_id: str, project_id: str, events: list) -> ToolContext:
    return ToolContext(
        scope=S.Scope("project"),
        chat_id=None,
        owner_id=owner_id,
        lang="en",
        reg={},
        emit=events.append,
        project_id=project_id,
        manuscript=True,
    )


def test_the_project_tool_set_has_no_direct_writer():
    names = set(tool_names(True))
    assert not names & WRITERS
    assert set(PROJECT_TOOLS) <= names and "propose_edit" in names
    assert not set(PROJECT_TOOLS) & set(tool_names(False))  # related-work-only projects do not get them
    assert "never applied directly" in SCHEMAS["propose_edit"]["function"]["description"]


def test_propose_edit_creates_a_pending_suggestion_and_leaves_the_text(temp_db, fakes):
    owner = users.create_user(f"a{uuid.uuid4().hex[:8]}", "password123")
    pid = make_project(owner)
    fid = add_file(fakes, pid, "main.tex", TEXT)
    from sqa_papers.chat import store

    chat = store.create_chat(str(owner["id"]), pid, "", "en")
    turn_id = store.start_turn(str(chat["id"]), "make it snappier")
    ctx = _ctx(str(owner["id"]), pid, [])
    ctx.chat_id, ctx.turn_id = str(chat["id"]), turn_id
    res = dispatch(
        ctx,
        "propose_edit",
        {"path": "main.tex", "find": "fast", "replace": "quick", "rationale": "tone"},
        tool_names(True),
    )
    assert res.ok, res.text
    assert fakes.docs.texts[fid] == TEXT and fakes.docs.writes == []
    assert res.events and res.events[0]["type"] == "suggestion" and res.events[0]["status"] == "pending"
    with db.connection() as conn:
        row = conn.execute("SELECT * FROM suggestions WHERE id = %s", (res.events[0]["id"],)).fetchone()
    assert (str(row["turn_id"]), str(row["chat_id"]), res.events[0]["turn_id"]) == (
        turn_id,
        str(chat["id"]),
        turn_id,
    )
    assert (row["author_kind"], row["original"], row["replacement"], row["status"]) == (
        "agent",
        "fast",
        "quick",
        "pending",
    )
    ambiguous = dispatch(
        ctx, "propose_edit", {"path": "main.tex", "find": "e", "replace": "E"}, tool_names(True)
    )
    assert not ambiguous.ok and "include more context" in ambiguous.text


def test_viewers_cannot_propose_and_outsiders_cannot_read(temp_db, fakes):
    owner = users.create_user(f"a{uuid.uuid4().hex[:8]}", "password123")
    viewer = users.create_user(f"v{uuid.uuid4().hex[:8]}", "password123")
    outsider = users.create_user(f"o{uuid.uuid4().hex[:8]}", "password123")
    pid = make_project(owner, {str(viewer["id"]): "viewer"})
    add_file(fakes, pid, "main.tex", TEXT)
    read = dispatch(
        _ctx(str(viewer["id"]), pid, []), "read_project_file", {"path": "main.tex"}, tool_names(True)
    )
    assert read.ok and "1  We use transformers." in read.text
    edit = dispatch(
        _ctx(str(viewer["id"]), pid, []),
        "propose_edit",
        {"path": "main.tex", "find": "fast", "replace": "quick"},
        tool_names(True),
    )
    assert not edit.ok
    hidden = dispatch(
        _ctx(str(outsider["id"]), pid, []), "search_project", {"query": "fast"}, tool_names(True)
    )
    assert not hidden.ok and "not found" in hidden.text


def test_a_project_chat_runs_over_the_projects_papers(app, fakes):
    client, owner = signed_in(app)
    stranger, _ = signed_in(app)
    pid = make_project(owner)
    add_file(fakes, pid, "main.tex", TEXT)
    paper = ready_paper()
    with db.connection() as conn:
        conn.execute("INSERT INTO project_papers (project_id, paper_id) VALUES (%s, %s)", (pid, paper["id"]))
    assert stranger.post(f"/api/projects/{pid}/chats", json={}).status_code == 404
    chat = client.post(f"/api/projects/{pid}/chats", json={}).json()
    assert chat["project_id"] == pid
    assert [c["id"] for c in client.get(f"/api/projects/{pid}/chats").json()] == [chat["id"]]
    with client.stream(
        "POST", f"/api/projects/{pid}/chats/{chat['id']}/messages", json={"message": "Attention sentence"}
    ) as r:
        events = [json.loads(line[6:]) for line in r.iter_lines() if line.startswith("data: {")]
    done = [e for e in events if e["type"] == "done"]
    assert done and done[0]["status"] == "done"
    assert any(e["type"] == "tool" and e["name"] == "search" for e in events)
    assert engine._scope_of(chat).ids == [str(paper["id"])]
