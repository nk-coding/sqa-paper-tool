"""Guard (ADR 6 §7): with automatic archiving on, the owner gets ``project.auto_archive_soon`` once the
project is due within 7 days, whatever their watch level, once per quiet period; nobody else does."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from notify_support import inbox, team, watch

from sqa_papers import db
from sqa_papers.notify import archive_notice


def _quiet_for(pid: str, days: int) -> None:
    with db.connection() as conn:
        conn.execute("UPDATE projects SET updated_at = now() - %(d)s * interval '1 day',"
                     " auto_archive_baseline = now() - %(d)s * interval '1 day' WHERE id = %(p)s",
                     {"d": days, "p": pid})


def test_an_owner_hears_a_week_before_the_project_archives_itself(app):
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    watch(anna, t, "off")
    assert anna.patch(t["base"], json={"auto_archive_days": 30}).status_code == 200
    _quiet_for(t["pid"], 20)  # due in 10 days: not yet
    archive_notice.run()
    assert inbox(anna) == []

    _quiet_for(t["pid"], 25)  # due in 5 days
    archive_notice.run()
    archive_notice.run()
    got = inbox(anna)
    assert [(n["kind"], n["reason"], n["target"]["type"]) for n in got] == [
        ("project.auto_archive_soon", "owner", "project")]
    assert got[0]["detail"]["days"] == 30 and got[0]["actor"]["via"] == "system"
    assert inbox(ben) == []
