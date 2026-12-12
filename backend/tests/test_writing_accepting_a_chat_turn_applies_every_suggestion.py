"""Guard: "Accept all" of one chat turn accepts its suggestions one after the other (oldest first).
Each accept moves the text under the later suggestions; their anchors follow (B's sticky positions),
so every suggestion of the turn applies and none turns stale. The list carries ``chat_id`` and
``turn_id`` so the Review panel can group by turn."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from writing_fakes import add_file, fakes, make_project, override_project_gates  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import agent
from sqa_papers.writing.project import Who

TEXT = "Transformers are fast. They scale well. Attention is all you need.\n"
EDITS = [("fast", "remarkably quick"), ("scale well", "scale"), ("all you need", "central")]


@pytest.fixture
def gated(app, fakes):
    override_project_gates(app)
    yield app
    app.dependency_overrides.clear()


def _turn(owner_id: str, project_id: str) -> tuple[str, str]:
    with db.connection() as conn:
        chat = conn.execute("INSERT INTO chats (owner_id, project_id) VALUES (%s, %s) RETURNING id",
                            (owner_id, project_id)).fetchone()
        turn = conn.execute("INSERT INTO chat_turns (chat_id, seq, user_text) VALUES (%s, 0, 'tighten') "
                            "RETURNING id", (chat["id"],)).fetchone()
    return str(chat["id"]), str(turn["id"])


def test_every_suggestion_of_a_turn_applies_in_order(gated, fakes):
    if not fakes.real:
        pytest.skip("needs B's sticky positions (the fake anchors never shift)")
    client, owner = signed_in(gated)
    pid = make_project(owner)
    fid = add_file(fakes, pid, "main.tex", TEXT)
    chat_id, turn_id = _turn(str(owner["id"]), pid)
    who = Who(project_id=pid, role="owner", user_id=str(owner["id"]))
    with db.connection() as conn:
        for find, replace in EDITS:
            agent.propose_edit(conn, who, "main.tex", find, replace, chat_id=chat_id, turn_id=turn_id)
    listed = client.get(f"/api/projects/{pid}/suggestions").json()
    assert [(s["chat_id"], s["turn_id"]) for s in listed] == [(chat_id, turn_id)] * 3
    for s in sorted(listed, key=lambda s: s["created_at"]):
        resp = client.post(f"/api/projects/{pid}/suggestions/{s['id']}/accept")
        assert resp.status_code == 200, resp.text
    expected = TEXT
    for find, replace in EDITS:
        expected = expected.replace(find, replace)
    assert fakes.docs.texts[fid] == expected
    assert client.get(f"/api/projects/{pid}/suggestions").json() == []
