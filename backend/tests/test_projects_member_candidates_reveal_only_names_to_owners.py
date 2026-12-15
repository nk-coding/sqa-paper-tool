"""Guard: the member lookup (``GET /api/projects/{id}/member-candidates``) is an owner tool that
returns id, user name and display name of at most 10 users who are neither members nor invited —
nothing else, to nobody else. It is a prefix search (ADR 3 §11): the user name or a word of the
display name starts with the query."""
# ruff: noqa: F811

from db_fixtures import add_member, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers import db


def _rename(user: dict, display_name: str) -> None:
    with db.connection() as conn:
        conn.execute("UPDATE users SET display_name = %s WHERE id = %s", (display_name, user["id"]))


def test_owners_find_non_members_by_name_and_get_nothing_but_names(app, live_text):
    owner, owner_row, project = owner_with_project(app)
    url = f"/api/projects/{project['id']}/member-candidates"
    _, ada = signed_in(app)
    _rename(ada, "Ada Zyxwvut")
    found = owner.get(url, params={"q": "zyxwv"})
    assert found.status_code == 200, found.text
    expected = {"id": str(ada["id"]), "username": ada["username"], "display_name": "Ada Zyxwvut"}
    assert found.json() == [expected]
    by_username = owner.get(url, params={"q": ada["username"]}).json()
    assert [c["id"] for c in by_username] == [str(ada["id"])]
    assert owner.get(url, params={"q": owner_row["username"]}).json() == []  # members are not candidates
    assert owner.get(url, params={"q": "ada zy"}).json() == [expected]  # the whole display name
    assert owner.get(url, params={"q": "yxwv"}).json() == []  # a prefix search, not a substring one
    assert owner.get(url, params={"q": ada["username"][1:]}).json() == []
    invite = {"user_id": str(ada["id"]), "role": "viewer"}
    assert owner.post(f"/api/projects/{project['id']}/invitations", json=invite).status_code == 201
    assert owner.get(url, params={"q": "zyxwv"}).json() == []  # nor are invited users
    assert owner.get(url, params={"q": "z"}).status_code == 422
    assert owner.get(url, params={"q": "%_"}).json() == []  # LIKE wildcards match literally


def test_at_most_ten_candidates_and_no_disabled_users(app, live_text):
    owner, _, project = owner_with_project(app)
    users = [signed_in(app)[1] for _ in range(12)]
    for u in users:
        _rename(u, "Qwertzuiop Many")
    with db.connection() as conn:
        conn.execute("UPDATE users SET disabled = true WHERE id = %s", (users[0]["id"],))
    found = owner.get(f"/api/projects/{project['id']}/member-candidates", params={"q": "qwertzuiop"}).json()
    assert len(found) == 10 and str(users[0]["id"]) not in {c["id"] for c in found}
    assert all(set(c) == {"id", "username", "display_name"} for c in found)


def test_editors_strangers_guests_and_anonymous_callers_get_no_candidates(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    url = f"/api/projects/{pid}/member-candidates?q=user"
    editor, editor_row = signed_in(app)
    add_member(owner, pid, editor_row["id"], "editor")
    stranger, _ = signed_in(app)
    link = share_link(owner, pid, "editor")
    assert editor.get(url).status_code == 403
    assert stranger.get(url).status_code == 404
    assert stranger.get(url, headers={"X-Share-Token": link["token"]}).status_code == 403
    assert TestClient(app).get(url).status_code == 401
