"""Helpers for the live-document and anchor guards (``test_ydocs_*``, ``test_anchors_*``):
minimal user/project/file rows inserted directly, independent of the projects routes."""

from __future__ import annotations

import uuid

from sqa_papers import db
from sqa_papers.auth import users
from sqa_papers.ydocs import Actor, service

EDITOR = Actor("system")


def new_project() -> dict:
    owner = users.create_user(f"y{uuid.uuid4().hex[:8]}", "password123")
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO projects (slug, title, owner_id) VALUES (%s, 'Live docs', %s) RETURNING *",
            (f"live-{uuid.uuid4().hex[:8]}", owner["id"]),
        ).fetchone() | {"owner": owner}


def new_text_file(project: dict, text: str, path: str | None = None, generated: str | None = None) -> str:
    with db.connection() as conn:
        row = conn.execute(
            "INSERT INTO project_files (project_id, path, kind, generated) VALUES (%s, %s, 'text', %s) "
            "RETURNING id",
            (project["id"], path or f"f{uuid.uuid4().hex[:6]}.tex", generated),
        ).fetchone()
        service.create_text(conn, str(row["id"]), text, EDITOR)
    return str(row["id"])


def read(file_id: str) -> str:
    with db.connection() as conn:
        return service.read_text(conn, file_id)
