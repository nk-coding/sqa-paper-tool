"""Guard: a file at a commit is served like the live raw route — ``nosniff`` and ``CSP: sandbox``,
SVG as an attachment, HTML as plain text — so a committed ``evil.svg`` or page cannot run script
on the app origin."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from db_fixtures import temp_db  # noqa: F401
from fastapi.testclient import TestClient
from git_stubs import git_server, make_project, make_user  # noqa: F401

SVG = '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(document.cookie)"/>\n'


def test_files_at_a_commit_never_run_script_on_the_app_origin(git_server):
    _, app = git_server
    owner = make_user()
    files = {"evil.svg": SVG, "evil.html": "<script>alert(1)</script>\n", "main.tex": "Hello\n"}
    project = make_project(owner, files)
    api = TestClient(app, headers={"X-Test-User": str(owner["id"])})
    sha = api.post(f"/api/projects/{project['id']}/git/snapshot").json()["committed"]
    seen = {}
    for path in files:
        resp = api.get(f"/api/projects/{project['id']}/history/{sha}/files/{path}")
        assert resp.status_code == 200, resp.text
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["content-security-policy"] == "sandbox"
        seen[path] = (resp.headers["content-type"], resp.headers["content-disposition"])
    assert seen["evil.svg"][1].startswith("attachment")
    assert seen["evil.html"][0].startswith("text/plain")
    assert seen["main.tex"][0].startswith("text/x-tex") and seen["main.tex"][1].startswith("inline")
