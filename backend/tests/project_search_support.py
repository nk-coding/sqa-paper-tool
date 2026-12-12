"""Shared helpers for the project search / replace guards (no tests here)."""

from __future__ import annotations

from test_projects_support import files_by_path, owner_with_project

from sqa_papers import db
from sqa_papers.projects import store, textdocs


def project_with(app, texts: dict[str, str]):
    """An empty project of a signed-in owner holding ``texts`` (path → content)."""
    client, user, project = owner_with_project(app, template="empty")
    with db.connection() as conn:
        actor = textdocs.make_actor("user", str(user["id"]))
        for path, text in texts.items():
            store.create_text_file(conn, project["id"], path, text, actor)
    return client, project["id"], files_by_path(client, project["id"])


def search(client, pid: str, q: str, **params):
    return client.get(f"/api/projects/{pid}/search", params={"q": q, **params})


def text_of(file_id: str) -> str:
    with db.connection() as conn:
        return textdocs.read_text(conn, file_id)
