"""Guard: automatic archiving (docs/develop/data-model.md, "Automatic archiving") is off unless the owner
switches it on, and then archives a project only once it was quiet for the chosen days; any recorded
activity (here a project chat) restarts the count. The worker's run announces and logs each archive."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import project_of

from sqa_papers import db
from sqa_papers.projects import auto_archive


def _age(pid: str, days: int) -> None:
    """Last activity and baseline ``days`` ago (as if nobody touched the project since)."""
    with db.connection() as conn:
        conn.execute("UPDATE projects SET updated_at = now() - %(d)s * interval '1 day',"
                     " auto_archive_baseline = now() - %(d)s * interval '1 day' WHERE id = %(p)s",
                     {"d": days, "p": pid})


def _archived(pid: str) -> dict:
    with db.connection() as conn:
        return conn.execute("SELECT archived, auto_archived_at FROM projects WHERE id = %s",
                            (pid,)).fetchone()


def _run(monkeypatch) -> list[tuple]:
    published = []
    monkeypatch.setattr(auto_archive.events, "publish",
                        lambda conn, pid, kind, data: published.append((pid, kind, data)))
    auto_archive.run()
    return published


def test_a_project_without_the_setting_is_never_archived(app, monkeypatch):
    owner, _ = signed_in(app)
    pid = project_of(owner, "Dormant but not opted in")
    assert owner.get(f"/api/projects/{pid}").json()["auto_archive_days"] is None
    _age(pid, 4000)
    _run(monkeypatch)
    assert _archived(pid)["archived"] is False


def test_a_project_is_archived_only_after_its_quiet_period(app, monkeypatch):
    owner, _ = signed_in(app)
    pid = project_of(owner, "Opted in")
    assert owner.patch(f"/api/projects/{pid}", json={"auto_archive_days": 30}).status_code == 200

    _age(pid, 29)
    assert not [p for p in _run(monkeypatch) if p[0] == pid]
    assert _archived(pid)["archived"] is False
    with db.connection() as conn:
        soon = [str(r["id"]) for r in auto_archive.due_soon(conn, within_days=2)]
    assert pid in soon  # the hook for warnings before archiving

    _age(pid, 31)
    published = _run(monkeypatch)
    assert (pid, "project", {"fields": ["archived"], "automatic": True}) in published
    state = _archived(pid)
    assert state["archived"] is True and state["auto_archived_at"] is not None


def test_activity_beyond_the_project_row_keeps_it_open(app, monkeypatch):
    owner, user = signed_in(app)
    pid = project_of(owner, "Busy in the chat")
    owner.patch(f"/api/projects/{pid}", json={"auto_archive_days": 30})
    _age(pid, 60)
    with db.connection() as conn:
        conn.execute("INSERT INTO chats (owner_id, project_id, title, updated_at)"
                     " VALUES (%s, %s, 'Talk', now() - interval '5 days')", (user["id"], pid))
    _run(monkeypatch)
    assert _archived(pid)["archived"] is False
    listed = [p for p in owner.get("/api/projects").json() if p["id"] == pid][0]
    assert listed["auto_archive_at"] is not None  # due 25 days from now
