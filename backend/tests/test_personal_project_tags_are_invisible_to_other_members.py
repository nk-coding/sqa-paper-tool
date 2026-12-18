"""Guard: project tags are personal (docs/develop/data-model.md, "Personal project tags"). A member's
tags show only in their own project list; another member of the same project sees none of them and
cannot read, rename, recolour, delete or use them."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import member, project_of


def _tags_in_list(client, pid) -> list[str]:
    listed = client.get("/api/projects")
    assert listed.status_code == 200, listed.text
    return [t["name"] for p in listed.json() if p["id"] == pid for t in p["tags"]]


def test_a_members_tags_show_only_in_their_own_project_list(app):
    owner, _ = signed_in(app)
    other, other_user = signed_in(app)
    pid = project_of(owner, "Shared")
    member(owner, pid, other_user, "editor")

    tag = owner.post("/api/me/tags", json={"name": "Thesis", "colour": "blue"})
    assert tag.status_code == 201, tag.text
    put = owner.put(f"/api/me/projects/{pid}/tags", json={"tag_ids": [tag.json()["id"]]})
    assert put.status_code == 200, put.text
    assert [t["name"] for t in put.json()] == ["Thesis"]

    assert _tags_in_list(owner, pid) == ["Thesis"]
    assert _tags_in_list(other, pid) == []
    assert other.get("/api/me/tags").json() == []
    assert other.get(f"/api/projects/{pid}").json().get("tags") is None  # the project itself carries none


def test_another_users_tag_cannot_be_changed_deleted_or_used(app):
    owner, _ = signed_in(app)
    other, other_user = signed_in(app)
    pid = project_of(owner, "Shared")
    member(owner, pid, other_user, "editor")
    tag_id = owner.post("/api/me/tags", json={"name": "Mine", "colour": "green"}).json()["id"]

    assert other.patch(f"/api/me/tags/{tag_id}", json={"name": "Stolen"}).status_code == 404
    assert other.delete(f"/api/me/tags/{tag_id}").status_code == 404
    assert other.put(f"/api/me/projects/{pid}/tags", json={"tag_ids": [tag_id]}).status_code == 404
    assert [t["name"] for t in owner.get("/api/me/tags").json()] == ["Mine"]


def test_tags_are_renamed_recoloured_and_deleted_by_their_user(app):
    client, _ = signed_in(app)
    pid = project_of(client)
    tag_id = client.post("/api/me/tags", json={"name": "Draft", "colour": "grey"}).json()["id"]
    assert client.post("/api/me/tags", json={"name": "draft", "colour": "red"}).status_code == 409
    assert client.post("/api/me/tags", json={"name": "X", "colour": "magenta"}).status_code == 422
    client.put(f"/api/me/projects/{pid}/tags", json={"tag_ids": [tag_id]})

    changed = client.patch(f"/api/me/tags/{tag_id}", json={"name": "Submitted", "colour": "violet"})
    assert changed.json() == {"id": tag_id, "name": "Submitted", "colour": "violet"}
    assert client.get("/api/me/tags").json()[0]["projects"] == 1
    assert client.delete(f"/api/me/tags/{tag_id}").status_code == 204
    assert _tags_in_list(client, pid) == []
