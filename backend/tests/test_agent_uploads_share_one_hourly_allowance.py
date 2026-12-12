"""Guard: agent uploads (upload_project_file, upload_paper_pdf and the multipart routes called with a
token) share one allowance per user and hour (access/project_tools/limits.py); people are not
limited; a viewer-role token cannot upload at all."""
# ruff: noqa: F811

import base64

from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import member, project_of
from test_projects_support import live_text  # noqa: F401

from sqa_papers.access.project_tools import limits

WRITE = ("read", "register", "projects:read", "projects:write")


def _upload(client, path: str):
    return client.post("/api/v1/agent/tools/upload_project_file",
                       json={"path": path, "content_base64": base64.b64encode(b"\x89PNG data").decode()})


def test_uploads_beyond_the_hourly_allowance_are_refused_on_every_path(app, live_text, monkeypatch):
    monkeypatch.setattr(limits, "UPLOADS_PER_HOUR", 2)
    owner, _ = signed_in(app)
    pid = project_of(owner)
    agent, _ = agent_client(app, owner, scopes=WRITE, project_id=pid)

    assert _upload(agent, "figures/a.png").status_code == 200
    assert agent.post(f"/api/projects/{pid}/files/upload", data={"path": "figures/b.png"},
                      files={"file": ("b.png", b"\x89PNG data", "image/png")}).status_code == 201
    refused = _upload(agent, "figures/c.png")
    assert refused.status_code == 429 and refused.json()["code"] == "rate_limited"
    rest = agent.post(f"/api/projects/{pid}/files/upload", data={"path": "figures/d.png"},
                      files={"file": ("d.png", b"\x89PNG data", "image/png")})
    assert rest.status_code == 429
    person = owner.post(f"/api/projects/{pid}/files/upload", data={"path": "figures/e.png"},
                        files={"file": ("e.png", b"\x89PNG data", "image/png")})
    assert person.status_code == 201


def test_a_token_of_a_viewer_cannot_upload_or_move_files(app, live_text):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    reader_client, reader = signed_in(app)
    member(owner, pid, reader, "editor")
    agent, _ = agent_client(app, reader_client, scopes=WRITE, project_id=pid)
    member(owner, pid, reader, "viewer")
    assert _upload(agent, "figures/a.png").status_code == 403
    moved = agent.post("/api/v1/agent/tools/move_project_file",
                       json={"path": "main.tex", "new_path": "x.tex"})
    assert moved.status_code == 403
