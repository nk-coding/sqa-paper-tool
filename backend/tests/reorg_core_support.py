"""Helpers for the ``test_reorg_core_*`` guards: projects holding papers, viewers of each kind."""

from __future__ import annotations

import uuid

from db_fixtures import signed_in
from test_projects_support import new_project

from sqa_papers import db
from sqa_papers.access.common import Viewer


def member_with_project(app, title: str = "Related work") -> tuple:
    """(client, user row, project) — the user owns a fresh project."""
    client, user = signed_in(app)
    return client, user, new_project(client, title=title)


def hold(project_id, paper_id, *, confidential: bool = False, source: str = "search") -> None:
    """Put a store paper into a project directly (as if it had been added there)."""
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO project_papers (project_id, paper_id, source, confidential) VALUES (%s, %s, %s, %s)"
            " ON CONFLICT (project_id, paper_id) DO UPDATE SET confidential = EXCLUDED.confidential",
            (str(project_id), str(paper_id), source, confidential))


def token_viewer(user: dict, project_id) -> Viewer:
    """An agent token of ``user`` bound to ``project_id`` (as the token layer builds it)."""
    return Viewer(user_id=str(user["id"]), token_id=str(uuid.uuid4()), scopes=frozenset({"read"}),
                  project_id=str(project_id) if project_id else None)


def guest_viewer(project_id) -> Viewer:
    return Viewer(user_id=None, share_link_id=str(uuid.uuid4()), project_id=str(project_id))


def member_viewer(user: dict, project_id=None) -> Viewer:
    return Viewer(user_id=str(user["id"]), project_id=str(project_id) if project_id else None)


def unique_doi() -> str:
    return f"10.5555/reorg.{uuid.uuid4().hex[:10]}"
