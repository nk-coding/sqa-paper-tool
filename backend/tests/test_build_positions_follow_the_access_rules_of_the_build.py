"""Guard: ``GET /api/projects/{id}/builds/{n}/positions`` has the access rules of the build's PDF and
SyncTeX: members, view links and project tokens read it, strangers get 404, anonymous callers 401. A new
build with a PDF announces ``positions: pending`` until the worker's position build ran; then the
comment thread's anchor id has a start and an end and every marked source line has its place. The
compile service is faked (positions_fakes)."""
# ruff: noqa: F811

from __future__ import annotations

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from positions_fakes import FakeCompiler, project_with_thread
from test_projects_support import live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers.builds import client, positions


@pytest.fixture
def fake(monkeypatch) -> FakeCompiler:
    compiler = FakeCompiler()
    monkeypatch.setattr(client, "compile", compiler)
    monkeypatch.setattr(positions, "DEBOUNCE", 0)
    return compiler


def test_a_build_is_pending_until_its_position_build_ran_then_ready(app, live_text, fake):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    _, anchor = project_with_thread(owner, pid)
    build = owner.post(f"/api/projects/{pid}/compile").json()
    assert build["positions"] == "pending"
    assert build["positions_url"].endswith(f"/builds/{build['number']}/positions")
    assert owner.get(build["positions_url"]).json() == {"status": "pending", "items": {}, "sentences": []}

    assert positions.run_due() == 1
    warm, background = fake.calls[-1]
    assert background and warm.startswith(f"{pid}-") and warm.endswith("-pos")  # its own warm directory
    body = owner.get(build["positions_url"]).json()
    assert body["status"] == "ready", body
    item = body["items"][anchor]
    assert item["start"]["page"] == 1 and item["start"]["y"] == pytest.approx(114, abs=0.01)
    assert item["start"]["x"] < item["end"]["x"]
    assert {(s["path"], s["side"]) for s in body["sentences"]} >= {("sections/introduction.tex", "start"),
                                                                   ("sections/introduction.tex", "end")}
    assert owner.get(f"/api/projects/{pid}/builds/{build['number']}").json()["positions"] == "ready"


def test_members_view_links_and_tokens_read_positions_strangers_do_not(app, live_text, fake):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    _, anchor = project_with_thread(owner, pid)
    build = owner.post(f"/api/projects/{pid}/compile").json()
    positions.run_due()
    url = build["positions_url"]
    assert anchor in owner.get(url).json()["items"]

    token = share_link(owner, pid, "viewer")["token"]
    assert anchor in TestClient(app).get(url, params={"share": token}).json()["items"]
    agent, _ = agent_client(app, owner, scopes=("projects:read",), project_id=pid)
    assert agent.get(url).status_code == 200

    stranger, _ = signed_in(app)
    assert stranger.get(url).status_code == 404
    assert TestClient(app).get(url).status_code == 401
    assert owner.get(f"/api/projects/{pid}/builds/99/positions").status_code == 404
