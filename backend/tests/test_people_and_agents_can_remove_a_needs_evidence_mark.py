"""Guard (decision 2026-12-20): members (``DELETE …/statements/{id}``, Verify's "Remove mark", key D)
and agents (``remove_needs_evidence``) remove a needs-evidence mark alike. Removing deletes the mark and
its anchor, never the text; an unknown mark is not found. Marks are no verification, so this is no
exception to "only people verify"."""
# ruff: noqa: F811

import uuid

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import mark_body, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import project as P

QUOTE = "We build a new tool."


def _state(pid: str, fid: str) -> tuple[int, int, str]:
    """(marks, their anchors, the file's text)."""
    with db.connection() as conn:
        marks = conn.execute("SELECT count(*) AS n FROM written_statements WHERE project_id = %s",
                             (pid,)).fetchone()["n"]
        anchors = conn.execute("SELECT count(*) AS n FROM anchors a JOIN written_statements w ON "
                               "w.anchor_id = a.id WHERE w.project_id = %s", (pid,)).fetchone()["n"]
        return marks, anchors, P.read_text(conn, fid)


def _all_anchors(pid: str) -> int:
    with db.connection() as conn:
        return conn.execute("SELECT count(*) AS n FROM anchors WHERE project_id = %s", (pid,)).fetchone()["n"]


def test_a_member_removes_an_agents_mark_and_the_text_stays(app, fakes):
    s = setup_project(app, fakes)
    before = _all_anchors(s["pid"])
    made = tool(s["token"], "mark_needs_evidence", path="main.tex", quote=QUOTE).json()
    assert _state(s["pid"], s["fid"])[:2] == (1, 1)
    text = _state(s["pid"], s["fid"])[2]
    gone = s["member"].delete(f"/api/projects/{s['pid']}/statements/{made['statement']}")
    assert gone.status_code == 204, gone.text
    assert _state(s["pid"], s["fid"]) == (0, 0, text) and QUOTE in text
    assert _all_anchors(s["pid"]) == before  # the mark's anchor went with it
    again = s["member"].delete(f"/api/projects/{s['pid']}/statements/{made['statement']}")
    assert again.status_code == 404


def test_an_agent_removes_a_members_mark(app, fakes):
    s = setup_project(app, fakes)
    made = s["member"].post(f"/api/projects/{s['pid']}/statements", json=mark_body(s["fid"], QUOTE)).json()
    removed = tool(s["token"], "remove_needs_evidence", statement=made["id"], reason="our own contribution")
    assert removed.status_code == 200, removed.text
    assert removed.json()["removed"] is True
    marks, anchors, text = _state(s["pid"], s["fid"])
    assert (marks, anchors) == (0, 0) and QUOTE in text
    assert tool(s["token"], "remove_needs_evidence", statement=str(uuid.uuid4())).status_code == 404
    assert tool(s["token"], "remove_needs_evidence", statement="nope").status_code == 404
