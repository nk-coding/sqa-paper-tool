"""Guards: generated files (the managed sqa-refs.bib) cannot be changed by users (409)."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401


def test_users_cannot_rename_delete_or_overwrite_a_generated_file(app, live_text):
    client, _, project = owner_with_project(app)
    pid = project["id"]
    bib = files_by_path(client, pid)["sqa-refs.bib"]
    assert bib["generated"] == "sqa-refs"
    url = f"/api/projects/{pid}/files/{bib['id']}"
    assert client.patch(url, json={"path": "refs.bib"}).status_code == 409
    assert client.delete(url).status_code == 409
    upload = client.post(f"/api/projects/{pid}/files/upload", files={"file": ("sqa-refs.bib", b"@x{y}")},
                         data={"path": "sqa-refs.bib"})
    assert upload.status_code == 409
    assert upload.json()["code"] == "read_only"
    assert "sqa-refs.bib" in files_by_path(client, pid)


def test_a_folder_holding_a_generated_file_cannot_be_moved_or_deleted(app, live_text):
    from sqa_papers import db
    from sqa_papers.projects import store, textdocs

    client, _, project = owner_with_project(app, template="empty")
    pid = project["id"]
    with db.connection() as conn:
        store.create_text_file(conn, pid, "bib/managed.bib", "", textdocs.system_actor(),
                               generated="sqa-refs")
    folder = files_by_path(client, pid)["bib"]
    assert client.delete(f"/api/projects/{pid}/files/{folder['id']}").status_code == 409
    assert client.patch(f"/api/projects/{pid}/files/{folder['id']}", json={"path": "b"}).status_code == 409


def test_users_cannot_create_generated_files_through_the_store(app, live_text):
    import pytest

    from sqa_papers import db
    from sqa_papers.projects import store, textdocs
    from sqa_papers.projects.errors import ReadOnly

    _, user, project = owner_with_project(app, template="empty")
    with db.connection() as conn, pytest.raises(ReadOnly):
        store.create_text_file(conn, project["id"], "x.bib", "", textdocs.make_actor("user", str(user["id"])),
                               generated="sqa-refs")
