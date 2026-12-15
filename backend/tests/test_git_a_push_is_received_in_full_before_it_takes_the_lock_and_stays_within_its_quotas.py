"""Guard (ADR 3 §12 Git, review H8): a push body is received in full, capped and uncompressed, before
``receive-pack`` runs; a client that trickles its pack holds neither the project's git lock nor a
database connection; ``receive.maxInputSize``, the per-push cap and the per-repository quota refuse
oversized pushes without writing to the repository; upload-pack bodies are buffered only up to a
small cap."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import base64
import gzip
import http.client
import os
import socket
import time
from urllib.parse import urlsplit

import psycopg
import pytest
from db_fixtures import temp_db  # noqa: F401
from git_stubs import git, git_server, git_token, live_text, make_project, make_user  # noqa: F401

from sqa_papers import db
from sqa_papers.config import settings
from sqa_papers.gitrepo import access as access_mod
from sqa_papers.gitrepo import incoming, lock, smart_http
from sqa_papers.gitrepo import repo as repo_mod


@pytest.fixture
def setting():
    """Set a (frozen) setting for one test."""
    old: dict = {}

    def _set(name: str, value) -> None:
        old.setdefault(name, getattr(settings, name))
        object.__setattr__(settings, name, value)

    yield _set
    for name, value in old.items():
        object.__setattr__(settings, name, value)


def _setup(base: str, tmp_path):
    owner = make_user()
    project = make_project(owner, {"main.tex": "start\n"})
    parts = urlsplit(base)
    secret = git_token(owner, project)
    url = f"{parts.scheme}://{owner['username']}:{secret}@{parts.netloc}/git/{project['slug']}.git"
    git(tmp_path, "clone", url, "a")
    return project, tmp_path / "a", (owner["username"], secret)


def _objects(project) -> int:
    return incoming.disk_usage(repo_mod.path(project["id"]) / "objects")


def _post(base: str, project, creds, body: bytes, headers: dict[str, str]):
    parts = urlsplit(base)
    conn = http.client.HTTPConnection(parts.hostname, parts.port, timeout=10)
    auth = base64.b64encode(f"{creds[0]}:{creds[1]}".encode()).decode()
    conn.request("POST", f"/git/{project['slug']}.git/git-receive-pack", body=body,
                 headers={"Authorization": f"Basic {auth}",
                          "Content-Type": "application/x-git-receive-pack-request", **headers})
    resp = conn.getresponse()
    return resp.status, resp.read()


def _commit_random(work, name: str, size: int) -> None:
    (work / name).write_bytes(os.urandom(size))
    git(work, "add", name)
    git(work, "commit", "-qm", f"add {name}")


def test_a_trickled_push_holds_neither_the_git_lock_nor_a_database_connection(git_server, tmp_path):
    base, _ = git_server
    project, _work, creds = _setup(base, tmp_path)
    parts = urlsplit(base)
    auth = base64.b64encode(f"{creds[0]}:{creds[1]}".encode()).decode()
    sock = socket.create_connection((parts.hostname, parts.port), timeout=10)
    head = (f"POST /git/{project['slug']}.git/git-receive-pack HTTP/1.1\r\nHost: x\r\n"
            f"Authorization: Basic {auth}\r\nContent-Type: application/x-git-receive-pack-request\r\n"
            "Content-Length: 100000\r\n\r\n").encode()
    sock.sendall(head + b"0" * 1000)  # the rest never comes
    try:
        incoming_dir = repo_mod.root() / ".incoming"
        deadline = time.time() + 10
        while not any(incoming_dir.glob(f"{project['id']}-*")) and time.time() < deadline:
            time.sleep(0.05)
        assert any(incoming_dir.glob(f"{project['id']}-*")), "the body is being received"
        with psycopg.connect(settings.database_url, autocommit=True) as other:
            got = other.execute("SELECT pg_try_advisory_lock(hashtext(%s))", (lock.key(project["id"]),))
            assert got.fetchone()[0] is True, "the slow push must not hold the project's git lock"
            other.execute("SELECT pg_advisory_unlock(hashtext(%s))", (lock.key(project["id"]),))
        stats = db.get_pool().get_stats()
        assert stats["pool_size"] - stats["pool_available"] == 0, "no pooled connection is checked out"
        status, _ = _post(base, project, creds, b"0000", {})
        assert status == 429, "a second push to the same project waits for the first to be received"
    finally:
        sock.close()


def test_a_compressed_push_body_is_refused_and_writes_nothing(git_server, tmp_path):
    base, _ = git_server
    project, _work, creds = _setup(base, tmp_path)
    before = _objects(project)
    bomb = gzip.compress(b"\0" * (4 * 1024 * 1024))
    status, _ = _post(base, project, creds, bomb, {"Content-Encoding": "gzip"})
    assert status == 415
    assert _objects(project) == before


def test_a_push_over_the_push_cap_is_refused_by_length_and_while_streaming(git_server, tmp_path, setting):
    base, _ = git_server
    project, work, creds = _setup(base, tmp_path)
    setting("git_push_max_mb", 1)
    before = _objects(project)
    status, _ = _post(base, project, creds, b"0" * (1024 * 1024 + 10), {})
    assert status == 413
    _commit_random(work, "big.bin", 1024 * 1024 + 4096)
    proc = git(work, "push", "origin", "main", check=False)
    assert proc.returncode != 0
    assert live_text(project, "big.bin") is None
    assert _objects(project) == before


def test_a_push_that_would_exceed_the_repository_quota_is_refused(git_server, tmp_path, monkeypatch):
    base, _ = git_server
    project, work, _creds = _setup(base, tmp_path)
    used = incoming.disk_usage(repo_mod.path(project["id"]))
    monkeypatch.setattr(incoming, "repo_max_bytes", lambda: used + 20 * 1024)
    _commit_random(work, "noise.bin", 64 * 1024)
    proc = git(work, "push", "origin", "main", check=False)
    assert proc.returncode != 0
    assert live_text(project, "noise.bin") is None
    monkeypatch.setattr(incoming, "repo_max_bytes", lambda: used + 10 * 1024 * 1024)
    assert git(work, "push", "origin", "main", check=False).returncode == 0, "within the quota it works"


def test_receive_pack_gets_max_input_size_and_upload_pack_a_small_buffer(git_server, tmp_path):
    base, _ = git_server
    project, _work, _creds = _setup(base, tmp_path)
    repo = repo_mod.ensure(project["id"])
    configured = repo_mod.git.text(repo, "config", "--get", "receive.maxInputSize")
    assert int(configured) == settings.git_push_max_mb * 1024 * 1024

    class Req:
        method, headers = "POST", {"content-encoding": "gzip", "content-length": "5"}
        client = None

        class url:  # noqa: N801
            query = ""

    who = access_mod.GitAccess(str(project["id"]), project["slug"], "editor", username="x")
    receive = smart_http.cgi_env(Req, who, "git-receive-pack", smart_http.RECEIVE)
    upload = smart_http.cgi_env(Req, who, "git-upload-pack", smart_http.UPLOAD)
    assert "HTTP_CONTENT_ENCODING" not in receive, "receive-pack bodies are never inflated"
    pairs = {receive[f"GIT_CONFIG_KEY_{i}"]: receive[f"GIT_CONFIG_VALUE_{i}"]
             for i in range(int(receive["GIT_CONFIG_COUNT"]))}
    assert int(pairs["receive.maxInputSize"]) == settings.git_push_max_mb * 1024 * 1024
    assert int(upload["GIT_HTTP_MAX_REQUEST_BUFFER"]) <= 10 * 1024 * 1024
    assert smart_http.UPLOAD_BUFFER_BYTES <= 10 * 1024 * 1024
