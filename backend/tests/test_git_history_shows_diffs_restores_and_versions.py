"""Guard: the history API lists snapshots with their authors, shows diffs and old file
contents, restores an old state as live edits (editors only) and tags named versions."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from db_fixtures import temp_db  # noqa: F401
from fastapi.testclient import TestClient
from git_stubs import edit_live, git_server, live_text, make_project, make_user  # noqa: F401

from sqa_papers import db
from sqa_papers.gitrepo import repo as repo_mod


def _client(app, user: dict) -> TestClient:
    return TestClient(app, headers={"X-Test-User": str(user["id"])})


def test_history_shows_diffs_restores_and_versions(git_server):
    _, app = git_server
    owner, alice, bob, viewer = make_user(), make_user(), make_user(), make_user()
    roles = {str(alice["id"]): "editor", str(bob["id"]): "editor", str(viewer["id"]): "viewer"}
    project = make_project(owner, {"main.tex": "version one\n"}, **roles)
    api, pid = _client(app, owner), project["id"]
    first = api.post(f"/api/projects/{pid}/git/snapshot").json()["committed"]

    edit_live(project, "main.tex", "version two\n", alice)
    edit_live(project, "main.tex", "version two, by bob\n", bob)
    with db.connection() as conn:
        from git_stubs import actor, add_text

        add_text(conn, pid, "later.tex", "added later\n", actor("user", bob["id"]))
    second = api.post(f"/api/projects/{pid}/git/snapshot").json()["committed"]
    assert second and second != first

    log = api.get(f"/api/projects/{pid}/history").json()
    assert [c["sha"] for c in log] == [second, first]
    assert log[0]["authors"] == [alice["username"], bob["username"]]
    assert {(f["path"], f["status"]) for f in log[0]["files"]} == {("main.tex", "M"), ("later.tex", "A")}
    assert len(api.get(f"/api/projects/{pid}/history", params={"path": "later.tex"}).json()) == 1

    diff = api.get(f"/api/projects/{pid}/history/{second}/diff", params={"path": "main.tex"}).json()
    assert len(diff["files"]) == 1 and "-version one" in diff["files"][0]["diff"]
    old = api.get(f"/api/projects/{pid}/history/{first[:10]}/files/main.tex")
    assert old.status_code == 200 and old.text == "version one\n"
    assert api.get(f"/api/projects/{pid}/history/{first}/files/later.tex").status_code == 404
    assert api.get(f"/api/projects/{pid}/history/--all/diff").status_code == 404

    assert _client(app, viewer).post(f"/api/projects/{pid}/history/{first}/restore").status_code == 403
    restored = api.post(f"/api/projects/{pid}/history/{first}/restore", json={}).json()
    assert restored["restored"] == ["main.tex"] and restored["deleted"] == ["later.tex"]
    assert live_text(project, "main.tex") == "version one\n" and live_text(project, "later.tex") is None
    assert api.get(f"/api/projects/{pid}/history").json()[0]["sha"] == restored["head"]


def test_versions_are_tags_and_the_git_info_reports_state(git_server):
    _, app = git_server
    owner, viewer = make_user(), make_user()
    project = make_project(owner, {"main.tex": "draft\n"}, **{str(viewer["id"]): "viewer"})
    api, pid = _client(app, owner), project["id"]

    info = api.get(f"/api/projects/{pid}/git").json()
    assert info["clone_url"].endswith(f"/git/{project['slug']}.git") and info["dirty"] is True
    assert "<share-token>" in info["clone_url_share_hint"]

    assert _client(app, viewer).post(f"/api/projects/{pid}/versions", json={"label": "x"}).status_code == 403
    made = api.post(f"/api/projects/{pid}/versions", json={"label": "Submitted"})
    assert made.status_code == 201, made.text
    version = made.json()
    assert version["tag"] == "v/1" and version["label"] == "Submitted"
    repo = repo_mod.path(pid)
    assert repo_mod.verify_commit(repo, version["commit_sha"]) == repo_mod.main_head(repo)
    assert (repo / "refs" / "tags" / "v" / "1").exists() or "v/1" in (repo / "packed-refs").read_text()
    edit_live(project, "main.tex", "draft 2\n", owner)
    assert api.post(f"/api/projects/{pid}/versions", json={"label": "Camera ready"}).json()["tag"] == "v/2"
    listed = _client(app, viewer).get(f"/api/projects/{pid}/versions").json()
    assert [v["label"] for v in listed] == ["Camera ready", "Submitted"]

    info = api.get(f"/api/projects/{pid}/git").json()
    assert info["dirty"] is False and info["head"] == listed[0]["commit_sha"] and info["last_snapshot_at"]
