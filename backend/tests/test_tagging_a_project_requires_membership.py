"""Guard: a user tags only projects they are a member of (docs/develop/data-model.md, "Personal project
tags"); a project they are not in answers like a missing one, and their links go when they leave."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import member, project_of

from sqa_papers import db


def _links_on(pid: str) -> int:
    with db.connection() as conn:
        return conn.execute("SELECT count(*) AS n FROM project_tag_links WHERE project_id = %s",
                            (pid,)).fetchone()["n"]


def test_a_non_member_cannot_tag_a_project(app):
    owner, _ = signed_in(app)
    stranger, _ = signed_in(app)
    pid = project_of(owner, "Private")
    tag_id = stranger.post("/api/me/tags", json={"name": "Spy", "colour": "red"}).json()["id"]

    refused = stranger.put(f"/api/me/projects/{pid}/tags", json={"tag_ids": [tag_id]})
    assert refused.status_code == 404, refused.text
    assert _links_on(pid) == 0


def test_a_former_members_tags_on_the_project_are_gone(app):
    owner, _ = signed_in(app)
    other, other_user = signed_in(app)
    pid = project_of(owner, "Shared for a while")
    member(owner, pid, other_user, "viewer")
    tag_id = other.post("/api/me/tags", json={"name": "Reading", "colour": "amber"}).json()["id"]
    assert other.put(f"/api/me/projects/{pid}/tags", json={"tag_ids": [tag_id]}).status_code == 200

    assert owner.delete(f"/api/projects/{pid}/members/{other_user['id']}").status_code == 204
    assert _links_on(pid) == 0
    assert other.get("/api/me/tags").json()[0]["projects"] == 0
    member(owner, pid, other_user, "viewer")  # re-joining does not bring the old link back
    assert [p["tags"] for p in other.get("/api/projects").json() if p["id"] == pid] == [[]]


def test_tags_need_a_session_and_agent_tokens_get_none(app):
    client, _ = signed_in(app)
    pid = project_of(client)
    agent, _ = agent_client(app, client, scopes=("read", "projects:read", "projects:write"), project_id=pid)
    assert agent.get("/api/me/tags").status_code == 401
    assert agent.put(f"/api/me/projects/{pid}/tags", json={"tag_ids": []}).status_code == 401
    client.cookies.clear()
    assert client.get("/api/me/tags").status_code == 401
