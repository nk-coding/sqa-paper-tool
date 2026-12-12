"""Guards (Postgres): who may read chats — the owner, other members only when shared, never outsiders."""
# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import member, project_of


def test_a_chat_is_private_to_its_owner(app):
    owner, _ = signed_in(app)
    other, other_row = signed_in(app)
    pid = project_of(owner)
    member(owner, pid, other_row, "editor")
    chat = owner.post(f"/api/projects/{pid}/chats", json={"title": "mine"})
    assert chat.status_code == 201, chat.text
    url = f"/api/projects/{pid}/chats/{chat.json()['id']}"

    assert owner.get(url).status_code == 200
    assert other.get(url).status_code == 404
    assert all(c["id"] != chat.json()["id"] for c in other.get(f"/api/projects/{pid}/chats").json())
    assert other.delete(url).status_code == 404
    assert owner.patch(url, json={"shared": True}).status_code == 200
    assert other.get(url).status_code == 200
    assert other.delete(url).status_code == 404  # shared means readable, not writable
