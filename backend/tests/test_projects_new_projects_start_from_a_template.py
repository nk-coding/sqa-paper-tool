"""Guards: project CRUD and the article template (main.tex, an \\input section, the managed bib)."""
# ruff: noqa: F811

import io
import zipfile

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, new_project  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import materialize


def test_the_article_template_wires_sections_and_references(app, live_text):
    client, user = signed_in(app)
    project = new_project(client, title="Über $x$ & Attention")
    assert project["role"] == "owner" and project["slug"].startswith("uber-x-attention-")
    tree = files_by_path(client, project["id"])
    assert set(tree) == {"main.tex", "sections", "sections/introduction.tex", "sqa-refs.bib"}
    main = client.get(f"/api/projects/{project['id']}/files/{tree['main.tex']['id']}/raw").text
    assert "\\documentclass{article}" in main and "\\input{sections/introduction}" in main
    assert "\\bibliography{sqa-refs}" in main and "\\bibliographystyle{plain}" in main
    assert "\\title{Über \\$x\\$ \\& Attention}" in main
    members = client.get(f"/api/projects/{project['id']}/members").json()
    assert [(m["user_id"], m["role"]) for m in members] == [(str(user["id"]), "owner")]


def test_materialize_and_download_give_the_live_sources(app, live_text):
    client, _ = signed_in(app)
    project = new_project(client)
    with db.connection() as conn:
        files = {f["path"]: f for f in materialize.files(conn, project["id"])}
    assert files["sqa-refs.bib"]["generated"] == "sqa-refs" and files["sections"]["data"] == b""
    resp = client.get(f"/api/projects/{project['id']}/download.zip")
    assert resp.status_code == 200 and resp.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(resp.content)).namelist()
    assert {"main.tex", "sections/introduction.tex", "sqa-refs.bib"} <= set(names)


def test_an_empty_project_can_be_patched_and_deleted_by_its_owner(app, live_text):
    client, _ = signed_in(app)
    project = new_project(client, template="empty")
    url = f"/api/projects/{project['id']}"
    assert files_by_path(client, project["id"]) == {}
    patched = client.patch(url, json={"title": "New", "engine": "xelatex", "settings": {"auto_compile": True},
                                      "archived": True})
    assert patched.status_code == 200, patched.text
    assert patched.json()["engine"] == "xelatex" and patched.json()["settings"] == {"auto_compile": True}
    assert client.patch(url, json={"main_path": "../x.tex"}).status_code == 422
    assert client.patch(url, json={"engine": "tex"}).status_code == 422
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
