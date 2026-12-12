"""Guards against compile DoS by viewer-level callers (view links, ``projects:read`` tokens):
unchanged sources return the newest build without compiling (for everybody), concurrent requests
share the running build, viewers start at most one build per project every
``VIEWER_MIN_INTERVAL`` seconds (429 + Retry-After), and an unchanged word count is served from
the cache. The compile service is faked."""
# ruff: noqa: F811

from __future__ import annotations

import threading
from types import SimpleNamespace

from db_fixtures import app, override, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers import db
from sqa_papers.builds import client, service

PDF = b"%PDF-1.5\n%%EOF\n"


def _counting(calls: list, gate: threading.Event | None = None, entered: threading.Event | None = None):
    def fake(project_id, engine, main, sources, timeout):
        calls.append(sorted(sources))
        if entered:
            entered.set()
        if gate:
            assert gate.wait(10)
        result = {"status": "success", "exit_code": 0, "duration_ms": 5, "latexmk_output": ""}
        return result, {"output.pdf": PDF}
    return fake


def _touch(owner, pid: str, name: str) -> None:
    assert owner.post(f"/api/projects/{pid}/files", json={"path": name, "content": name}).status_code < 300


def test_unchanged_sources_return_the_newest_build_without_compiling(app, live_text, monkeypatch):
    calls: list = []
    monkeypatch.setattr(client, "compile", _counting(calls))
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    token = share_link(owner, pid, "viewer")["token"]
    guest = TestClient(app)
    first = owner.post(f"/api/projects/{pid}/compile").json()
    for _ in range(5):
        assert owner.post(f"/api/projects/{pid}/compile").json()["number"] == first["number"]
        again = guest.post(f"/api/projects/{pid}/compile", params={"share": token})
        assert again.json()["number"] == first["number"]
    assert len(calls) == 1 and "_sources" not in again.json()["counts"]
    _touch(owner, pid, "notes.txt")
    assert owner.post(f"/api/projects/{pid}/compile").json()["number"] == first["number"] + 1
    assert len(calls) == 2


def test_viewers_start_at_most_one_build_per_interval(app, live_text, monkeypatch):
    calls: list = []
    monkeypatch.setattr(client, "compile", _counting(calls))
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    token = share_link(owner, pid, "viewer")["token"]
    guest = TestClient(app)
    assert guest.post(f"/api/projects/{pid}/compile", params={"share": token}).status_code == 200
    _touch(owner, pid, "a.txt")
    limited = guest.post(f"/api/projects/{pid}/compile", params={"share": token})
    assert limited.status_code == 429 and limited.json()["code"] == "rate_limited"
    assert limited.headers["retry-after"] == str(service.VIEWER_MIN_INTERVAL)
    assert owner.post(f"/api/projects/{pid}/compile").status_code == 200  # editors are not limited
    _touch(owner, pid, "b.txt")
    monkeypatch.setattr(service, "VIEWER_MIN_INTERVAL", 0)
    assert guest.post(f"/api/projects/{pid}/compile", params={"share": token}).status_code == 200
    assert len(calls) == 3


def test_failed_service_calls_are_not_reused(app, live_text, monkeypatch):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    with override(compiler_url="http://127.0.0.1:9"):
        assert owner.post(f"/api/projects/{pid}/compile").json()["status"] == "error"
    calls: list = []
    monkeypatch.setattr(client, "compile", _counting(calls))
    assert owner.post(f"/api/projects/{pid}/compile").json()["status"] == "success" and len(calls) == 1


def test_concurrent_requests_share_the_running_build(app, live_text, monkeypatch):
    calls: list = []
    gate, entered = threading.Event(), threading.Event()
    monkeypatch.setattr(client, "compile", _counting(calls, gate, entered))
    monkeypatch.setattr(service, "WAIT_POLL", 0.05)
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    editor = SimpleNamespace(user=None, can=lambda role: True)
    viewer = SimpleNamespace(user=None, can=lambda role: role == "viewer")
    results: dict = {}

    def run(name, who):
        results[name] = service.compile(db.connection, pid, who)["number"]

    first = threading.Thread(target=run, args=("first", editor))
    first.start()
    assert entered.wait(10)
    waiters = [threading.Thread(target=run, args=(f"w{i}", who)) for i, who in
               enumerate([editor, viewer, viewer, editor])]
    for t in waiters:
        t.start()
    gate.set()
    for t in [first, *waiters]:
        t.join(20)
    assert len(calls) == 1 and set(results.values()) == {results["first"]} and len(results) == 5


def test_an_unchanged_word_count_is_served_from_the_cache(app, live_text, monkeypatch):
    runs: list = []

    def fake(project_id, main, sources, timeout=30):
        runs.append(main)
        return {"words": len(runs), "per_file": []}

    monkeypatch.setattr(client, "wordcount", fake)
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    assert [owner.get(f"/api/projects/{pid}/wordcount").json()["words"] for _ in range(3)] == [1, 1, 1]
    _touch(owner, pid, "c.tex")
    assert owner.get(f"/api/projects/{pid}/wordcount").json()["words"] == 2
