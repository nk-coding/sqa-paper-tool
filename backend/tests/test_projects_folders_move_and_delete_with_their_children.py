"""Guards: the file tree keeps parents implicit, moves folders with their children and follows main.tex."""
# ruff: noqa: F811

import io
import zipfile

from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_creating_a_nested_file_creates_its_folders(app, live_text):
    client, _, project = owner_with_project(app, template="empty")
    pid = project["id"]
    resp = client.post(f"/api/projects/{pid}/files", json={"path": "a/b/c.tex", "content": "hi"})
    assert resp.status_code == 201, resp.text
    tree = files_by_path(client, pid)
    assert {p: f["kind"] for p, f in tree.items()} == {"a": "folder", "a/b": "folder", "a/b/c.tex": "text"}
    assert client.post(f"/api/projects/{pid}/files", json={"path": "a/b/c.tex"}).status_code == 409
    assert client.post(f"/api/projects/{pid}/files", json={"path": "a/b/c.tex/d.tex"}).status_code == 409
    raw = client.get(f"/api/projects/{pid}/files/{tree['a/b/c.tex']['id']}/raw")
    assert raw.text == "hi" and raw.headers["content-type"].startswith("text/x-tex")


def test_moving_a_folder_moves_its_children_and_the_main_file(app, live_text):
    client, _, project = owner_with_project(app)
    pid = project["id"]
    client.post(f"/api/projects/{pid}/files", json={"path": "src", "kind": "folder"})
    main = files_by_path(client, pid)["main.tex"]

    def move(file_id: str, path: str) -> int:
        return client.patch(f"/api/projects/{pid}/files/{file_id}", json={"path": path}).status_code

    assert move(main["id"], "src/main.tex") == 200
    assert client.get(f"/api/projects/{pid}").json()["main_path"] == "src/main.tex"
    src = files_by_path(client, pid)["src"]
    assert move(src["id"], "paper/src") == 200
    tree = files_by_path(client, pid)
    assert "paper/src/main.tex" in tree and "src/main.tex" not in tree and tree["paper"]["kind"] == "folder"
    assert client.get(f"/api/projects/{pid}").json()["main_path"] == "paper/src/main.tex"
    assert move(tree["paper"]["id"], "paper/src/inner") == 422
    assert move(tree["paper"]["id"], "sections") == 409


def test_deleting_a_folder_deletes_everything_below_it(app, live_text):
    client, _, project = owner_with_project(app)
    pid = project["id"]
    sections = files_by_path(client, pid)["sections"]
    assert client.delete(f"/api/projects/{pid}/files/{sections['id']}").status_code == 204
    assert not any(p.startswith("sections") for p in files_by_path(client, pid))


def test_uploads_split_into_text_and_binary_and_zips_unpack(app, live_text):
    client, _, project = owner_with_project(app, template="empty")
    pid = project["id"]
    up = client.post(f"/api/projects/{pid}/files/upload", files={"file": ("fig.png", PNG)},
                     data={"path": "figures/fig.png"})
    assert up.status_code == 201 and up.json()["files"][0]["kind"] == "binary"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("proj/main.tex", "\\documentclass{article}")
        zf.writestr("proj/img/logo.png", PNG)
        zf.writestr("proj/latin1.tex", "caf\xe9".encode("latin-1"))
    up = client.post(f"/api/projects/{pid}/files/upload", files={"file": ("proj.zip", buf.getvalue())},
                     data={"path": "imported"})
    assert up.status_code == 201, up.text
    tree = files_by_path(client, pid)
    assert tree["imported/main.tex"]["kind"] == "text"
    assert tree["imported/img/logo.png"]["kind"] == "binary"
    assert tree["imported/latin1.tex"]["kind"] == "binary"  # not UTF-8: kept as bytes
    raw = client.get(f"/api/projects/{pid}/files/{tree['imported/img/logo.png']['id']}/raw")
    assert raw.content == PNG and raw.headers["content-type"] == "image/png"
