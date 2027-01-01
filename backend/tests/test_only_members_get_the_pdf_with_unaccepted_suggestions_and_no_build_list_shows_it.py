"""Guard: the preview PDF prints suggestions nobody accepted, so agent tokens, share links and strangers
get none of it; it is no build of the project (list, latest and numbers stay as they were); identical
inputs are compiled once and a new suggestion makes a new preview."""
# ruff: noqa: F811

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from positions_fakes import SENTENCE, FakeCompiler, project_with_thread
from test_projects_support import live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers.builds import client
from sqa_papers.builds.preview import _word_beside


@pytest.fixture
def fake(monkeypatch) -> FakeCompiler:
    compiler = FakeCompiler()
    monkeypatch.setattr(client, "compile", compiler)
    return compiler


@pytest.fixture
def setup(app, live_text, fake):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    intro, _ = project_with_thread(owner, pid)
    return owner, pid, intro


def _suggest(owner, pid, intro, find, replacement):
    at = owner.get(f"/api/projects/{pid}/files/{intro}/raw").text.index(find)
    made = owner.post(f"/api/projects/{pid}/suggestions", json={
        "file_id": intro, "start": at, "end": at + len(find), "replacement": replacement})
    assert made.status_code == 201, made.text
    return made.json()


def test_the_preview_is_reused_marked_and_never_a_build(setup, fake):
    owner, pid, intro = setup
    sug = _suggest(owner, pid, intro, SENTENCE, "Attention replaces recurrence.")
    builds = owner.get(f"/api/projects/{pid}/builds").json()
    url = f"/api/projects/{pid}/suggestion-preview"
    first = owner.post(url).json()
    assert first["status"] == "success" and [c["id"] for c in first["changes"]] == [sug["id"]]
    assert "Attention replaces recurrence." in first["texts"][intro]
    assert owner.get(first["pdf_url"]).content.startswith(b"%PDF")
    assert owner.get(first["synctex_url"]).status_code == 200
    compiles = len(fake.calls)
    assert fake.calls[-1][0].endswith("-prev")  # its own warm directory
    assert owner.post(url).json()["id"] == first["id"] and len(fake.calls) == compiles

    marks = owner.get(first["positions_url"]).json()
    assert marks["status"] == "ready", marks
    assert marks["items"][sug["anchor"]["id"]]["start"]["page"] == 1
    assert owner.get(first["positions_url"]).json() == marks and len(fake.calls) == compiles + 1

    assert owner.get(f"/api/projects/{pid}/builds").json() == builds
    _suggest(owner, pid, intro, "\\section", "\n\\section")
    assert owner.post(url).json()["id"] != first["id"]


def test_tokens_guests_and_strangers_get_nothing_of_it(setup, app):
    owner, pid, intro = setup
    _suggest(owner, pid, intro, SENTENCE, "Attention replaces recurrence.")
    url = f"/api/projects/{pid}/suggestion-preview"
    made = owner.post(url).json()
    urls = [made["pdf_url"], made["synctex_url"], made["positions_url"]]
    agent, _ = agent_client(app, owner, scopes=("projects:read", "projects:write"), project_id=pid)
    stranger, _ = signed_in(app)
    link = {"share": share_link(owner, pid, "editor")["token"]}
    for who, params in ((agent, {}), (stranger, {}), (TestClient(app), link), (stranger, link)):
        assert who.post(url, params=params).status_code in (401, 403, 404)
        for u in urls:
            assert who.get(u, params=params).status_code in (401, 403, 404), u


def test_a_busy_compile_service_gives_no_marks_now_but_the_next_request_tries_again(setup, fake, monkeypatch):
    from sqa_papers.builds import preview

    owner, pid, intro = setup
    sug = _suggest(owner, pid, intro, SENTENCE, "")
    monkeypatch.setattr(preview, "MARKS_PATIENCE", -1)
    fake.busy = 1
    made = owner.post(f"/api/projects/{pid}/suggestion-preview").json()
    assert owner.get(made["positions_url"]).json()["status"] == "unavailable"
    assert sug["anchor"]["id"]
    assert owner.get(made["positions_url"]).json()["status"] == "ready"


def test_a_deletion_stands_at_the_near_side_of_the_word_beside_it():
    assert _word_beside("one two\nthree", 3) == (4, 7, "start")        # deleted before "two"
    assert _word_beside("one two.\nthree", 7) == (4, 7, "end")         # before the full stop: after "two"
    assert _word_beside("\n\nthree", 0) == (0, 0, "end")               # an empty line has none
