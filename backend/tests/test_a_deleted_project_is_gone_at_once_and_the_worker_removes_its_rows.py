"""Guard for deleting a project (docs/develop/data-model.md, "Deleting a project"): the request only marks
the project and takes away every way in, so the owner never waits for the rows; the worker removes them.
Until then nobody, member, guest, token or git, sees the project, and no background sweep picks it up."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

import pytest
from db_fixtures import add_member, agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient

from sqa_papers import admin_usage, db, housekeeping, jobs, worker
from sqa_papers.builds import auto
from sqa_papers.gitrepo import access as git_access
from sqa_papers.gitrepo import jobs as git_jobs
from sqa_papers.projects import deletion, registry


@pytest.fixture
def shared(app):
    """A project with a member, an invitation, a share link and an agent token."""
    owner, _ = signed_in(app)
    member, member_row = signed_in(app)
    invited, invited_row = signed_in(app)
    made = owner.post("/api/projects", json={"title": "Doomed", "template": "article"})
    pid, slug = made.json()["id"], made.json()["slug"]
    add_member(owner, pid, member_row["id"])
    sent = owner.post(f"/api/projects/{pid}/invitations", json={"user_id": str(invited_row["id"]),
                                                                "role": "viewer"})
    assert sent.status_code == 201, sent.text
    link = owner.post(f"/api/projects/{pid}/share-links", json={"role": "viewer"})
    assert link.status_code == 201, link.text
    agent, _ = agent_client(app, owner, scopes=("read", "projects:read"), project_id=pid)
    with db.connection() as conn:
        conn.execute("DELETE FROM jobs")
        conn.execute("DELETE FROM projects WHERE deleted_at IS NOT NULL")  # left by the tests before
    return {"app": app, "owner": owner, "member": member, "invited": invited, "pid": pid, "slug": slug,
            "guest": TestClient(app, headers={"X-Share-Token": link.json()["token"]}), "agent": agent}


def _rows(pid: str) -> int:
    with db.connection() as conn:
        return conn.execute("SELECT (SELECT count(*) FROM projects WHERE id = %(p)s)"
                            " + (SELECT count(*) FROM project_files WHERE project_id = %(p)s) AS n",
                            {"p": pid}).fetchone()["n"]


def _removals() -> list[dict]:
    with db.connection() as conn:
        return conn.execute("SELECT status, payload FROM jobs WHERE kind = %s", (deletion.KIND,)).fetchall()


def test_nobody_sees_the_project_once_the_request_returns(shared):
    s, url = shared, f"/api/projects/{shared['pid']}"
    for who in ("owner", "member", "guest", "agent"):
        assert s[who].get(url).status_code == 200, who
    assert s["member"].delete(url).status_code == 403
    assert s["owner"].delete(url).status_code == 204

    assert _rows(s["pid"]) > 1  # the rows are still there: removing them is the worker's job
    for who in ("owner", "member", "guest", "agent"):
        assert s[who].get(url).status_code in (401, 404), who
    for who in ("owner", "member"):
        assert s["pid"] not in {p["id"] for p in s[who].get("/api/projects").json()}
    assert s["invited"].get("/api/invitations").json() == []
    assert s["owner"].get("/api/tokens").json() == []
    with db.connection() as conn:
        assert git_access._project(conn, s["slug"]) is None
        assert registry.get_project(conn, s["pid"]) is None
        assert s["pid"] not in str(admin_usage.overview(conn))
    assert s["owner"].delete(url).status_code == 404
    assert len(_removals()) == 1


def test_the_worker_removes_the_rows_and_only_of_a_marked_project(shared):
    assert deletion.remove({"project_id": shared["pid"]}) == {"deleted": False}
    assert _rows(shared["pid"]) > 1
    shared["owner"].delete(f"/api/projects/{shared['pid']}")
    assert worker.run_one([deletion.KIND])
    assert _rows(shared["pid"]) == 0
    assert [r["status"] for r in _removals()] == ["done"]


def test_no_background_sweep_picks_up_a_marked_project(shared):
    pid = shared["pid"]
    shared["owner"].delete(f"/api/projects/{pid}")
    with db.connection() as conn:  # an edit that was still on its way when the project was deleted
        conn.execute("UPDATE projects SET dirty_at = now(), autobuild_since = NULL")
        conn.execute("UPDATE projects SET dirty_at = NULL WHERE id <> %s", (pid,))
        conn.execute("UPDATE projects SET autobuild_since = '-infinity' WHERE id = %s", (pid,))
        assert conn.execute(auto._CLAIM_SQL, {"debounce": 0, "max_delay": 0}).fetchone() is None
        assert conn.execute(auto._NEXT_DUE_SQL, {"debounce": 0, "max_delay": 0}).fetchone()["wait"] is None
    assert git_jobs.sweep(idle=0) == 0


def test_housekeeping_queues_a_removal_that_failed_for_good_again(shared):
    shared["owner"].delete(f"/api/projects/{shared['pid']}")
    assert deletion.requeue() == 0  # one is waiting
    with db.connection() as conn:
        conn.execute("UPDATE jobs SET status = 'failed' WHERE kind = %s", (deletion.KIND,))
    assert deletion.requeue() == 1
    assert sorted(r["status"] for r in _removals()) == ["failed", "queued"]
    assert "deleted projects" in dict(housekeeping.TASKS)
    assert deletion.KIND in jobs.handlers()
