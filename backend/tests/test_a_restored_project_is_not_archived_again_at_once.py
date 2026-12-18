"""Guard: restoring an automatically archived project (or changing the setting) restarts its quiet
period (docs/develop/data-model.md, "Automatic archiving"): the next hourly run does not archive it
again just because its last activity is old."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import project_of

from sqa_papers import db
from sqa_papers.projects import auto_archive


def _set(pid: str, sql: str) -> None:
    with db.connection() as conn:
        conn.execute(f"UPDATE projects SET {sql} WHERE id = %s", (pid,))


def _state(pid: str) -> dict:
    with db.connection() as conn:
        return conn.execute("SELECT archived, auto_archived_at FROM projects WHERE id = %s",
                            (pid,)).fetchone()


def test_a_restored_project_gets_a_full_quiet_period_again(app, monkeypatch):
    monkeypatch.setattr(auto_archive.events, "publish", lambda *a: None)
    owner, _ = signed_in(app)
    pid = project_of(owner, "Archived by the worker")
    owner.patch(f"/api/projects/{pid}", json={"auto_archive_days": 30})
    _set(pid, "updated_at = now() - interval '90 days', auto_archive_baseline = now() - interval '90 days'")
    auto_archive.run()
    assert _state(pid)["archived"] is True

    assert owner.patch(f"/api/projects/{pid}", json={"archived": False}).status_code == 200
    assert _state(pid)["auto_archived_at"] is None
    _set(pid, "updated_at = now() - interval '90 days'")  # the activity date alone is still old
    auto_archive.run()
    assert _state(pid)["archived"] is False

    _set(pid, "auto_archive_baseline = now() - interval '31 days'")
    auto_archive.run()
    assert _state(pid)["archived"] is True


def test_changing_the_setting_restarts_the_count(app, monkeypatch):
    monkeypatch.setattr(auto_archive.events, "publish", lambda *a: None)
    owner, _ = signed_in(app)
    pid = project_of(owner, "Long quiet")
    owner.patch(f"/api/projects/{pid}", json={"auto_archive_days": 30})
    _set(pid, "updated_at = now() - interval '90 days', auto_archive_baseline = now() - interval '90 days'")

    assert owner.patch(f"/api/projects/{pid}", json={"auto_archive_days": 60}).status_code == 200
    _set(pid, "updated_at = now() - interval '90 days'")
    auto_archive.run()
    assert _state(pid)["archived"] is False
