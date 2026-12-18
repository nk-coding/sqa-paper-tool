"""Guard: what docs/develop/agent-parity.md excludes for agents is refused to project tokens even where
the route itself stays open to them for other fields (named as ``guard`` in access/agent_parity.py)."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper, project_of

from sqa_papers import db

WRITE = ("read", "register", "projects:read", "projects:write")


def test_a_token_cannot_archive_delete_or_auto_archive_its_project(app):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    agent, _ = agent_client(app, owner, scopes=WRITE, project_id=pid)

    refused = agent.patch(f"/api/projects/{pid}", json={"archived": True})
    assert refused.status_code == 403, refused.text
    assert agent.patch(f"/api/projects/{pid}", json={"auto_archive_days": 30}).status_code == 403
    assert agent.patch(f"/api/projects/{pid}", json={"auto_archive_days": None}).status_code == 403
    assert agent.delete(f"/api/projects/{pid}").status_code == 403
    with db.connection() as conn:
        row = conn.execute("SELECT archived, auto_archive_days FROM projects WHERE id = %s",
                           (pid,)).fetchone()
    assert row["archived"] is False and row["auto_archive_days"] is None
    assert agent.patch(f"/api/projects/{pid}", json={"title": "Renamed by the agent"}).status_code == 200
    assert owner.patch(f"/api/projects/{pid}", json={"archived": True}).status_code == 200


def test_a_token_cannot_flip_the_confidential_flag(app):
    """Tokens see confidential papers (capped) and may note or remove them, but the flag that decides
    what they get whole stays with the members (decision 2026-12-11)."""
    owner, _ = signed_in(app)
    pid = project_of(owner)
    agent, _ = agent_client(app, owner, scopes=WRITE, project_id=pid)
    secret, open_ = held_paper(pid, confidential=True), held_paper(pid)

    base = f"/api/projects/{pid}/papers"
    assert agent.patch(f"{base}/{open_['id']}", json={"confidential": True}).status_code == 403
    assert agent.patch(f"{base}/{secret['id']}", json={"confidential": False}).status_code == 403
    confirmed = agent.patch(f"{base}/{secret['id']}", json={"confidential": False, "confirm": True})
    assert confirmed.status_code == 403  # ADR 3 §3: confirming changes nothing for tokens
    assert agent.patch(f"{base}/{secret['id']}", json={"note": "seen by the agent"}).status_code == 200
    with db.connection() as conn:
        rows = {str(r["paper_id"]): r["confidential"] for r in conn.execute(
            "SELECT paper_id, confidential FROM project_papers WHERE project_id = %s", (pid,))}
    assert rows == {str(secret["id"]): True, str(open_["id"]): False}
    assert owner.patch(f"{base}/{open_['id']}", json={"confidential": True}).status_code == 200
