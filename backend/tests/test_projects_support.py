"""Shared helpers for the ``test_projects_*`` guards (no tests here).

Text content belongs to stream B (``sqa_papers.ydocs.service``). When that module is not
importable yet, ``live_text`` swaps in a small in-memory stand-in with the same contract so the
project guards still run; with the real module present, the real one is used.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from types import SimpleNamespace

import pytest
from db_fixtures import signed_in

from sqa_papers.projects import textdocs


@dataclass(frozen=True)
class FakeActor:
    origin: str
    user_id: str | None = None
    token_id: str | None = None
    share_link_id: str | None = None


def _fake_service() -> SimpleNamespace:
    texts: dict[str, str] = {}

    def create_text(conn, file_id, text, actor):
        texts[str(file_id)] = text

    def replace_text(conn, file_id, text, actor):
        changed = texts.get(str(file_id)) != text
        texts[str(file_id)] = text
        return 1 if changed else None

    return SimpleNamespace(Actor=FakeActor, create_text=create_text, replace_text=replace_text,
                           read_text=lambda conn, file_id: texts.get(str(file_id), ""))


def real_ydocs_available() -> bool:
    try:
        module = importlib.import_module("sqa_papers.ydocs.service")
    except ImportError:
        return False
    return all(hasattr(module, n) for n in ("create_text", "read_text", "replace_text"))


@pytest.fixture
def live_text(monkeypatch):
    if not real_ydocs_available():
        fake = _fake_service()
        monkeypatch.setattr(textdocs, "service", lambda: fake)
    yield


def new_project(client, title: str = "Attention survey", template: str = "article") -> dict:
    resp = client.post("/api/projects", json={"title": title, "template": template})
    assert resp.status_code == 201, resp.text
    return resp.json()


def files_by_path(client, project_id: str, headers: dict | None = None) -> dict[str, dict]:
    resp = client.get(f"/api/projects/{project_id}/files", headers=headers or {})
    assert resp.status_code == 200, resp.text
    return {f["path"]: f for f in resp.json()}


def owner_with_project(app, template: str = "article"):
    client, user = signed_in(app)
    return client, user, new_project(client, template=template)


def share_link(client, project_id: str, role: str) -> dict:
    resp = client.post(f"/api/projects/{project_id}/share-links", json={"role": role, "label": role})
    assert resp.status_code == 201, resp.text
    return resp.json()
