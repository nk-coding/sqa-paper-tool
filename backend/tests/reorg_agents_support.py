"""Helpers for the ``test_reorg_agents_*`` guards: projects holding papers, project tokens."""

from __future__ import annotations

from db_fixtures import add_member, agent_client, ready_paper, signed_in
from fastapi.testclient import TestClient

from sqa_papers import db


def project_of(client: TestClient, title: str = "Agents", *, manuscript: bool = True) -> str:
    made = client.post("/api/projects", json={"title": title, "template": "article"})
    assert made.status_code == 201, made.text
    pid = made.json()["id"]
    if not manuscript:
        with db.connection() as conn:
            conn.execute("UPDATE projects SET manuscript = false WHERE id = %s", (pid,))
    return pid


def hold(project_id: str, paper_id, *, confidential: bool = False) -> None:
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO project_papers (project_id, paper_id, source, confidential)"
            " VALUES (%s, %s, 'search', %s)"
            " ON CONFLICT (project_id, paper_id) DO UPDATE SET confidential = EXCLUDED.confidential",
            (str(project_id), str(paper_id), confidential))


def held_paper(project_id: str, *, confidential: bool = False, **kw) -> dict:
    """An analysed paper (one search chunk over its sentences) held by the project."""
    paper = ready_paper(**kw)
    with db.connection() as conn:
        conn.execute(
            "INSERT INTO chunks (file_id, paper_id, section_key, text, page_from, page_to, item_ids) "
            "SELECT file_id, paper_id, 'sec:1', string_agg(text, ' ' ORDER BY ordinal), 1, 1, "
            "array_agg(id ORDER BY ordinal) FROM items WHERE file_id = %s AND kind = 'sentence' "
            "GROUP BY file_id, paper_id", (paper["current_file_id"],))
    hold(project_id, paper["id"], confidential=confidential)
    return paper


def member(client: TestClient, project_id: str, user: dict, role: str = "editor") -> None:
    """Set ``user``'s role; a non-member is invited and accepts first (ADR 3 §11)."""
    resp = client.put(f"/api/projects/{project_id}/members/{user['id']}", json={"role": role})
    if resp.status_code == 404 and resp.json().get("code") == "not_a_member":
        add_member(client, project_id, user["id"], role)
    else:
        assert resp.status_code < 300, resp.text


def token_for(app, client: TestClient, project_id: str, scopes=("read", "register", "verify")):
    return agent_client(app, client, scopes=scopes, project_id=project_id)


__all__ = ["held_paper", "hold", "member", "project_of", "signed_in", "token_for"]
