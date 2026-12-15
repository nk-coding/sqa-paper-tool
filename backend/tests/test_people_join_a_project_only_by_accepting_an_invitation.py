"""Guard (ADR 3 §11): adding someone to a project creates an invitation. Until the invitee accepts,
the project is not in their list and they have no access at all; they may decline, the owner may
withdraw. Only the owner invites, in a session: no editor, token or share-link guest; and only the
invitee answers their own invitation."""
# ruff: noqa: F811

from db_fixtures import add_member, agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import live_text, owner_with_project, share_link  # noqa: F401


def _invite(owner: TestClient, pid: str, user: dict, role: str = "editor"):
    return owner.post(f"/api/projects/{pid}/invitations", json={"user_id": str(user["id"]), "role": role})


def _project_ids(client: TestClient) -> set[str]:
    return {p["id"] for p in client.get("/api/projects").json()}


def test_an_invitee_has_no_access_until_accepting(app, live_text):
    owner, owner_row, project = owner_with_project(app)
    pid = project["id"]
    invitee, row = signed_in(app)
    sent = _invite(owner, pid, row, "commenter")
    assert sent.status_code == 201, sent.text
    assert sent.json()["role"] == "commenter" and sent.json()["user_id"] == str(row["id"])
    assert pid not in _project_ids(invitee)
    assert invitee.get(f"/api/projects/{pid}").status_code == 404
    assert invitee.get(f"/api/projects/{pid}/files").status_code == 404
    assert str(row["id"]) not in {m["user_id"] for m in owner.get(f"/api/projects/{pid}/members").json()}
    [mine] = invitee.get("/api/invitations").json()
    assert mine["project"]["id"] == pid and mine["role"] == "commenter" and mine["invited_by"]
    assert [i["id"] for i in owner.get(f"/api/projects/{pid}/invitations").json()] == [mine["id"]]

    joined = invitee.post(f"/api/invitations/{mine['id']}/accept")
    assert joined.status_code == 200 and joined.json()["role"] == "commenter"
    assert pid in _project_ids(invitee) and invitee.get(f"/api/projects/{pid}").status_code == 200
    assert invitee.get("/api/invitations").json() == []
    assert owner.get(f"/api/projects/{pid}/invitations").json() == []
    assert invitee.post(f"/api/invitations/{mine['id']}/accept").status_code == 404  # used up


def test_declined_and_withdrawn_invitations_give_nothing(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    invitee, row = signed_in(app)
    first = _invite(owner, pid, row).json()
    assert invitee.post(f"/api/invitations/{first['id']}/decline").status_code == 204
    assert owner.get(f"/api/projects/{pid}/invitations").json() == []
    second = _invite(owner, pid, row).json()
    assert owner.delete(f"/api/projects/{pid}/invitations/{second['id']}").status_code == 204
    assert invitee.get("/api/invitations").json() == []
    assert invitee.post(f"/api/invitations/{second['id']}/accept").status_code == 404
    assert invitee.get(f"/api/projects/{pid}").status_code == 404 and pid not in _project_ids(invitee)


def test_inviting_again_replaces_the_pending_invitation_and_members_are_not_invited(app, live_text):
    owner, owner_row, project = owner_with_project(app)
    pid = project["id"]
    _, row = signed_in(app)
    _invite(owner, pid, row, "viewer")
    _invite(owner, pid, row, "editor")
    assert [i["role"] for i in owner.get(f"/api/projects/{pid}/invitations").json()] == ["editor"]
    assert _invite(owner, pid, owner_row).status_code == 409
    _, member_row = signed_in(app)
    add_member(owner, pid, member_row["id"], "viewer")
    assert _invite(owner, pid, member_row).status_code == 409
    # Changing a role is for members; a non-member is invited, never added directly.
    _, other = signed_in(app)
    put = owner.put(f"/api/projects/{pid}/members/{other['id']}", json={"role": "editor"})
    assert put.status_code == 404 and put.json()["code"] == "not_a_member"


def test_only_the_owner_invites_and_only_the_invitee_answers(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    editor, editor_row = signed_in(app)
    add_member(owner, pid, editor_row["id"], "editor")
    invitee, row = signed_in(app)
    stranger, _ = signed_in(app)
    token, _ = agent_client(app, owner, scopes=("projects:read", "projects:write"), project_id=pid)
    guest_headers = {"X-Share-Token": share_link(owner, pid, "editor")["token"]}
    assert _invite(editor, pid, row).status_code == 403
    assert _invite(stranger, pid, row).status_code == 404
    assert _invite(token, pid, row).status_code == 403
    assert stranger.post(f"/api/projects/{pid}/invitations", headers=guest_headers,
                         json={"user_id": str(row["id"]), "role": "editor"}).status_code == 403
    sent = _invite(owner, pid, row).json()
    assert editor.get(f"/api/projects/{pid}/invitations").status_code == 403
    assert token.get(f"/api/projects/{pid}/invitations").status_code == 403
    assert token.delete(f"/api/projects/{pid}/invitations/{sent['id']}").status_code == 403
    assert stranger.post(f"/api/invitations/{sent['id']}/accept").status_code == 404
    assert stranger.post(f"/api/invitations/{sent['id']}/decline").status_code == 404
    assert token.get("/api/invitations").status_code == 401  # personal: session only
    assert token.post(f"/api/invitations/{sent['id']}/accept").status_code == 401
    assert invitee.post(f"/api/invitations/{sent['id']}/accept").status_code == 200
