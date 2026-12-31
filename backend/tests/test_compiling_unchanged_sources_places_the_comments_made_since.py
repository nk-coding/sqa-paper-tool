"""Guard: Compile on unchanged sources reuses the build, but a comment made after its position build gets
its exact place: the position build runs once more (no new real build), the old positions stay in use
meanwhile and when the attempt fails, and nothing runs again once every anchor is known. The compile
service is faked (positions_fakes)."""
# ruff: noqa: F811

from __future__ import annotations

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from positions_fakes import SENTENCE, FakeCompiler, pdf, project_with_thread
from test_projects_support import live_text, owner_with_project  # noqa: F401

from sqa_papers.builds import client, positions


@pytest.fixture
def fake(monkeypatch) -> FakeCompiler:
    compiler = FakeCompiler()
    monkeypatch.setattr(client, "compile", compiler)
    monkeypatch.setattr(positions, "DEBOUNCE", 0)
    return compiler


def _built(app):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    intro, first = project_with_thread(owner, pid)
    build = owner.post(f"/api/projects/{pid}/compile").json()
    assert positions.run_due() == 1
    return owner, pid, intro, first, build


def _comment(owner, pid: str, intro: str, words: str) -> str:
    start = owner.get(f"/api/projects/{pid}/files/{intro}/raw").text.index(SENTENCE) + SENTENCE.index(words)
    made = owner.post(f"/api/projects/{pid}/threads", json={
        "file_id": intro, "start": start, "end": start + len(words), "body": "Later"})
    assert made.status_code == 201, made.text
    return made.json()["anchor"]["id"]


def test_a_later_comment_is_placed_by_the_next_compile_without_a_new_build(app, live_text, fake):
    owner, pid, intro, first, build = _built(app)
    owner.post(f"/api/projects/{pid}/compile")
    assert positions.run_due() == 0  # every anchor is known: nothing to do

    late = _comment(owner, pid, intro, "recurrence with attention")
    before = owner.get(build["positions_url"])
    again = owner.post(f"/api/projects/{pid}/compile").json()
    assert again["number"] == build["number"] and again["positions"] == "ready"
    waiting = owner.get(build["positions_url"]).json()
    assert waiting["status"] == "ready" and first in waiting["items"] and late not in waiting["items"]

    assert positions.run_due() == 1
    after = owner.get(build["positions_url"], headers={"If-None-Match": before.headers["etag"]})
    assert after.status_code == 200 and {first, late} <= set(after.json()["items"])
    same = owner.get(build["positions_url"], headers={"If-None-Match": after.headers["etag"]})
    assert same.status_code == 304
    owner.post(f"/api/projects/{pid}/compile")
    assert positions.run_due() == 0
    assert [background for _, background in fake.calls] == [False, True, True]


def test_a_refresh_that_is_declined_or_fails_keeps_the_positions(app, live_text, fake):
    owner, pid, intro, first, build = _built(app)
    _comment(owner, pid, intro, "attention everywhere")
    owner.post(f"/api/projects/{pid}/compile")
    fake.busy = 1
    assert positions.run_due() == 0
    assert first in owner.get(build["positions_url"]).json()["items"]
    fake.shadow = pdf(["Introduction", SENTENCE], dy=40)  # another layout: not usable
    assert positions.run_due() == 1
    body = owner.get(build["positions_url"]).json()
    assert body["status"] == "ready" and first in body["items"]
