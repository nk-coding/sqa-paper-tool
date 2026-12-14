"""Agent parity of track changes (docs/develop/track-changes.md, agent-parity.md): a project token
lists tracked changes, revises and withdraws its own pending suggestions, accepts or rejects all of a
file at once and switches "track changes for everyone" like the project settings dialog does."""
# ruff: noqa: F811

from __future__ import annotations

from db_fixtures import agent_client, app, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401

SUMMARY = "Write a short summary of the paper here."


def _tool(c, name, **args):
    return c.post(f"/api/v1/agent/tools/{name}", json=args)


def _setup(app):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    token, _ = agent_client(app, owner, scopes=("projects:read", "projects:write"), project_id=pid)
    main = files_by_path(owner, pid)["main.tex"]["id"]
    return owner, token, pid, main


def _text(owner, pid, fid) -> str:
    return owner.get(f"/api/projects/{pid}/files/{fid}/raw").text


def test_a_token_revises_and_withdraws_its_own_suggestion(app, live_text):
    owner, token, pid, main = _setup(app)
    made = _tool(token, "propose_edit", path="main.tex", find="short summary", replace="brief summary")
    sid = made.json()["suggestion"]["id"]
    revised = _tool(token, "revise_suggestion", suggestion=sid, replace="one-line summary")
    assert revised.status_code == 200, revised.text
    assert revised.json()["suggestion"]["replacement"] == "one-line summary"
    moved = _tool(token, "revise_suggestion", suggestion=sid, replace="Summarise", path="main.tex",
                  quote="Write a short summary")
    assert moved.json()["suggestion"]["original"] == "Write a short summary"
    assert _tool(token, "withdraw_suggestion", suggestion=sid).status_code == 200
    assert _tool(token, "list_suggestions").json()["suggestions"] == []
    assert SUMMARY in _text(owner, pid, main)


def test_a_token_accepts_all_tracked_changes_of_a_file(app, live_text):
    owner, token, pid, main = _setup(app)
    start = _text(owner, pid, main).index("short")
    typed = owner.post(f"/api/projects/{pid}/suggestions",
                       json={"file_id": main, "start": start, "end": start + 5, "replacement": "brief",
                             "tracked": True})
    assert typed.status_code == 201, typed.text
    listed = _tool(token, "list_suggestions").json()["suggestions"]
    assert [(s["tracked"], s["replacement"]) for s in listed] == [(True, "brief")]
    done = _tool(token, "review_all_suggestions", decision="accept", path="main.tex")
    assert done.status_code == 200, done.text
    assert done.json()["accepted"] == 1
    assert "Write a brief summary of the paper here." in _text(owner, pid, main)


def test_a_token_switches_track_changes_for_everyone(app, live_text):
    owner, token, pid, _ = _setup(app)
    out = _tool(token, "update_project_settings", track_changes=True)
    assert out.status_code == 200 and out.json()["track_changes"] is True
    assert owner.get(f"/api/projects/{pid}").json()["settings"]["track_changes"] is True
    bad = owner.patch(f"/api/projects/{pid}", json={"settings": {"track_changes": "yes"}})
    assert bad.status_code == 422
