"""Guard (ADR 3 §12 Storage, review M7c): every write into a project's file tree passes one per-project
quota (``PROJECT_MAX_FILES`` entries, ``PROJECT_MAX_MB`` bytes) in ``projects.store``; a refused write
answers 413 ``quota_exceeded`` and stores neither a row nor a blob. The zip download is streamed and
still unpacks to the project's files."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import io
import os
import types
import zipfile

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401

from sqa_papers import blobs, db
from sqa_papers.config import settings
from sqa_papers.projects import store, zipio
from sqa_papers.projects.errors import QuotaExceeded


@pytest.fixture
def quota():
    old = (settings.project_max_files, settings.project_max_mb)

    def _set(files: int, mb: int) -> None:
        object.__setattr__(settings, "project_max_files", files)
        object.__setattr__(settings, "project_max_mb", mb)

    yield _set
    _set(*old)


def _upload(client, pid: str, name: str, data: bytes, path: str | None = None):
    return client.post(f"/api/projects/{pid}/files/upload", files={"file": (name, data)},
                       data={"path": path if path is not None else name})


def _blob_count() -> int:
    root = blobs.blob_dir()
    return sum(1 for _ in root.rglob("*.pdf")) if root.exists() else 0


def test_an_upload_past_the_byte_quota_is_refused_and_stores_no_blob(app, live_text, quota):
    client, _, project = owner_with_project(app, template="empty")
    pid = project["id"]
    quota(100, 1)
    assert _upload(client, pid, "a.bin", os.urandom(600 * 1024)).status_code == 201
    blobs_before = _blob_count()
    resp = _upload(client, pid, "b.bin", os.urandom(600 * 1024))
    assert resp.status_code == 413 and resp.json()["code"] == "quota_exceeded"
    assert "b.bin" not in files_by_path(client, pid)
    assert _blob_count() == blobs_before, "a refused write stores no blob"
    grown = _upload(client, pid, "a.bin", os.urandom(1100 * 1024))
    assert grown.status_code == 413, "replacing a binary counts the difference"


def test_new_files_and_folders_past_the_file_quota_are_refused(app, live_text, quota):
    client, _, project = owner_with_project(app, template="empty")
    pid = project["id"]
    quota(3, 100)
    url = f"/api/projects/{pid}/files"
    assert client.post(url, json={"path": "a.tex", "content": "a"}).status_code == 201
    assert client.post(url, json={"path": "b.tex", "content": "b"}).status_code == 201
    resp = client.post(url, json={"path": "d/c.tex", "content": "c"})
    assert resp.status_code == 413, "the implicit folder counts too"
    assert set(files_by_path(client, pid)) == {"a.tex", "b.tex"}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("x.tex", "x")
        zf.writestr("y.tex", "y")
    assert _upload(client, pid, "p.zip", buf.getvalue(), path="").status_code == 413
    assert set(files_by_path(client, pid)) == {"a.tex", "b.tex"}


def test_git_imports_and_copies_write_through_the_same_quota(app, live_text, quota):
    """The store functions the git bridge and project copies call are the guarded ones."""
    _client, user, project = owner_with_project(app, template="empty")
    pid = project["id"]
    actor = types.SimpleNamespace(origin="git", user_id=str(user["id"]))
    quota(1, 1)
    with db.connection() as conn:
        store.write_binary(conn, pid, "one.bin", b"1", actor)
        for write in (lambda: store.write_binary(conn, pid, "two.bin", b"2", actor),
                      lambda: store.create_text_file(conn, pid, "two.tex", "2", actor),
                      lambda: store.insert_binary_row(conn, pid, "copy.bin", "0" * 64, 1, actor)):
            with pytest.raises(QuotaExceeded):
                write()
        conn.rollback()


def test_the_zip_download_is_streamed_and_holds_every_file(app, live_text, quota):
    client, _, project = owner_with_project(app, template="empty")
    pid = project["id"]
    payload = os.urandom(700 * 1024)
    assert _upload(client, pid, "fig/a.bin", payload, path="fig/a.bin").status_code == 201
    created = client.post(f"/api/projects/{pid}/files", json={"path": "main.tex", "content": "hi"})
    assert created.status_code == 201
    resp = client.get(f"/api/projects/{pid}/download.zip")
    assert resp.status_code == 200
    assert "content-length" not in resp.headers, "streamed, not built in memory first"
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        assert zf.read("fig/a.bin") == payload
        assert zf.read("main.tex") == b"hi"
        assert "fig/" in zf.namelist()


def test_the_zip_writer_reads_binaries_in_chunks_from_the_blob_store(tmp_path):
    blob = tmp_path / "blob"
    blob.write_bytes(b"z" * (3 * 256 * 1024 + 5))
    pieces = list(zipio.stream([{"path": "big.bin", "kind": "binary", "data": None, "blob": blob,
                                 "size": blob.stat().st_size}]))
    assert len(pieces) > 2, "yielded piece by piece"
    with zipfile.ZipFile(io.BytesIO(b"".join(pieces))) as zf:
        assert zf.read("big.bin") == blob.read_bytes()
