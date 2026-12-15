"""Guard (ADR 3 §12 "Chat", review M5a): the chat agent reads confidential papers whole, so a prompt
injection could make it write their text into a suggestion. Agent-authored replacements (and the
sentences their evidence names) reach external callers — agent tokens and share-link guests — only
once a member accepted them; members always see them. A token still reads back what its own user's
tokens proposed (it wrote that text), never a chat suggestion."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import share
from sqa_papers.writing import suggestions
from sqa_papers.writing.project import Who

fields = suggestions._replacement_fields

SECRET = "Attention sentence 2 of the confidential paper"


def _row(**kw) -> dict:
    return {"author_kind": "agent", "status": "pending", "chat_id": "c-1", "created_by": "u-1",
            "replacement": SECRET, "evidence": [{"sentence": SECRET, "address": "sqa:x#s:2"}], **kw}


def test_external_callers_get_no_pending_agent_replacement():
    hidden = fields(_row(), external=True)
    assert hidden == {"replacement": None, "replacement_withheld": True,
                      "evidence": [{"address": "sqa:x#s:2"}]}
    assert fields(_row(), external=False)["replacement"] == SECRET
    assert fields(_row(status="accepted"), external=True)["replacement"] == SECRET
    assert fields(_row(author_kind="user"), external=True)["replacement"] == SECRET
    for status in ("rejected", "stale"):
        assert fields(_row(status=status), external=True)["replacement"] is None


def test_a_token_reads_back_only_its_own_users_token_suggestions():
    mine = _row(chat_id=None)
    assert fields(mine, external=True, own="u-1")["replacement"] == SECRET
    assert fields(mine, external=True, own="u-2")["replacement"] is None
    assert fields(_row(), external=True, own="u-1")["replacement"] is None


def test_tokens_and_guests_see_the_chat_replacement_only_after_accept(app, fakes):
    client, owner = signed_in(app)
    pid = make_project(owner)
    token, _ = agent_client(app, client, scopes=("projects:read",), project_id=pid)
    with db.connection() as conn:
        link = share.create_link(conn, pid, "viewer", "guests", None, str(owner["id"]))
        chat = conn.execute("INSERT INTO chats (owner_id, project_id, title) VALUES (%s, %s, 'c') "
                            "RETURNING id", (owner["id"], pid)).fetchone()
    guest = TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": "Gast"})
    fid = add_file(fakes, pid, "main.tex", "Attention is fast.\n")
    who = Who(project_id=pid, role="owner", user_id=str(owner["id"]))
    with db.connection() as conn:
        made = suggestions.create(conn, who, file_id=fid, start=0, end=9, replacement=SECRET,
                                  author_kind="agent", chat_id=str(chat["id"]))
    url = f"/api/projects/{pid}/suggestions"
    for caller in (token, guest):
        listed = caller.get(url)
        assert listed.status_code == 200, listed.text
        assert SECRET not in listed.text and listed.json()[0]["replacement_withheld"] is True
    assert SECRET in client.get(url).text
    with db.connection() as conn:
        conn.execute("UPDATE suggestions SET status = 'accepted' WHERE id = %s", (made["id"],))
    for caller in (token, guest):
        assert SECRET in caller.get(url, params={"status": "accepted"}).text
