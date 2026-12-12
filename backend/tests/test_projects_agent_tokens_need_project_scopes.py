"""Guards: agent tokens reach their own project only with projects:* scopes, as their user's member
role; other projects (even of the same user) are not found."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from test_projects_support import live_text, owner_with_project  # noqa: F401

from sqa_papers import db


def test_a_token_without_project_scopes_is_refused(app, live_text):
    owner, _, project = owner_with_project(app)
    agent, _ = agent_client(app, owner, scopes=("read",), project_id=project["id"])
    assert agent.get(f"/api/projects/{project['id']}/files").status_code == 403


def test_projects_read_reads_and_projects_write_writes(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    reader, _ = agent_client(app, owner, scopes=("projects:read",), project_id=pid)
    writer, token = agent_client(app, owner, scopes=("projects:read", "projects:write"), project_id=pid)
    assert reader.get(f"/api/projects/{pid}/files").status_code == 200
    denied = reader.post(f"/api/projects/{pid}/files", json={"path": "x.tex"})
    assert denied.status_code == 403 and denied.json()["code"] == "insufficient_scope"
    assert writer.post(f"/api/projects/{pid}/files", json={"path": "x.tex"}).status_code == 201
    with db.connection() as conn:
        rows = conn.execute("SELECT tool FROM audit_log WHERE project_id = %s AND token_id = %s",
                            (pid, token["token"]["id"])).fetchall()
    assert any(r["tool"].startswith("project:POST") for r in rows)


def test_a_token_acts_with_its_users_role_and_never_manages_the_project(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    member, member_row = signed_in(app)
    owner.put(f"/api/projects/{pid}/members/{member_row['id']}", json={"role": "editor"})
    viewer_agent, _ = agent_client(app, member, scopes=("projects:read", "projects:write"), project_id=pid)
    owner.put(f"/api/projects/{pid}/members/{member_row['id']}", json={"role": "viewer"})
    assert viewer_agent.get(f"/api/projects/{pid}/files").status_code == 200
    assert viewer_agent.post(f"/api/projects/{pid}/files", json={"path": "y.tex"}).status_code == 403
    owner_agent, _ = agent_client(app, owner, scopes=("projects:read", "projects:write"), project_id=pid)
    assert owner_agent.get(f"/api/projects/{pid}/share-links").status_code == 403
    assert owner_agent.delete(f"/api/projects/{pid}").status_code == 403
    stranger, _ = signed_in(app)
    stranger_agent, _ = agent_client(app, stranger, scopes=("projects:read",))  # a project of their own
    assert stranger_agent.get(f"/api/projects/{pid}/files").status_code == 404
    elsewhere, _ = agent_client(app, owner, scopes=("projects:read",))  # the owner's other project
    assert elsewhere.get(f"/api/projects/{pid}/files").status_code == 404
