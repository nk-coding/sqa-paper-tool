"""Guard (ADR 8 §3, §4): only the project's owners start an export, never editors, agent tokens or share
links; only the owner who started it reads its progress and downloads the file. Any signed-in user
imports, as a job only they can follow; an upload above ``IMPORT_MAX_MB`` is refused at once and a file
that is no archive ends the job with the reason."""
# ruff: noqa: F811

from db_fixtures import add_member, agent_client, app, override, signed_in, temp_db  # noqa: F401
from test_projects_support import live_text  # noqa: F401

from sqa_papers import db, worker
from sqa_papers.projects.archive import service


def _project(app):
    owner, user = signed_in(app)
    pid = owner.post("/api/projects", json={"title": "Gated", "template": "article"}).json()["id"]
    return owner, user, pid


def _run(kind: str) -> None:
    assert worker.run_one([kind])


def test_only_owners_export_and_only_the_starter_gets_the_file(app, live_text):
    owner, _user, pid = _project(app)
    editor, editor_user = signed_in(app)
    add_member(owner, pid, editor_user["id"], "editor")
    token, _ = agent_client(app, owner, scopes=("projects:read", "projects:write", "read"), project_id=pid)
    assert editor.post(f"/api/projects/{pid}/export").status_code == 403
    assert token.post(f"/api/projects/{pid}/export").status_code == 403
    job = owner.post(f"/api/projects/{pid}/export")
    assert job.status_code == 202
    url = f"/api/projects/{pid}/exports/{job.json()['id']}"
    assert owner.get(url + "/file").status_code == 409
    _run(service.EXPORT)
    done = owner.get(url).json()
    assert done["status"] == "done" and done["download"].endswith(".sqaproj.zip") and "file" not in done
    got = owner.get(url + "/file")
    assert got.status_code == 200 and got.content[:2] == b"PK"
    assert done["download"] in got.headers["content-disposition"]
    co_owner, co_user = signed_in(app)
    add_member(owner, pid, co_user["id"], "editor")
    with db.connection() as conn:
        conn.execute("UPDATE project_members SET role = 'owner' WHERE project_id = %s AND user_id = %s",
                     (pid, co_user["id"]))
    assert co_owner.get(url).status_code == 404 and co_owner.get(url + "/file").status_code == 404
    assert editor.get(url + "/file").status_code == 403 and token.get(url + "/file").status_code == 403


def test_any_user_imports_and_only_they_follow_the_job(app, live_text):
    owner, _user, pid = _project(app)
    job = owner.post(f"/api/projects/{pid}/export").json()
    _run(service.EXPORT)
    archive = owner.get(f"/api/projects/{pid}/exports/{job['id']}/file").content
    importer, _importer = signed_in(app)
    started = importer.post("/api/projects/import", content=archive,
                            headers={"content-type": "application/zip"})
    assert started.status_code == 202
    url = f"/api/projects/imports/{started.json()['id']}"
    assert owner.get(url).status_code == 404
    _run(service.IMPORT)
    done = importer.get(url).json()
    assert done["status"] == "done" and done["report"]["trusted"]
    new = done["report"]["project"]["id"]
    assert importer.get(f"/api/projects/{new}").json()["role"] == "owner"
    assert list(service.imports_dir().iterdir()) == []


def test_an_oversized_or_broken_upload_is_refused(app):
    importer, _user = signed_in(app)
    with override(import_max_mb=1):
        too_big = importer.post("/api/projects/import", content=b"x" * (2 << 20))
    assert too_big.status_code == 413 and too_big.json()["code"] == "too_large"
    started = importer.post("/api/projects/import", content=b"no zip at all")
    _run(service.IMPORT)
    done = importer.get(f"/api/projects/imports/{started.json()['id']}").json()
    assert done["status"] == "failed" and done["problems"] == ["not a zip file"]
