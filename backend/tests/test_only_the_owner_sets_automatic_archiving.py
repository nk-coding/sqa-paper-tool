"""Guard: automatic archiving is the owner's setting (docs/develop/data-model.md, "Automatic archiving"):
editors and share-link guests are refused (tokens: test_tokens_are_refused_what_agent_parity_excludes.py),
the days stay within bounds, null switches it off, and the project tells when it will be archived."""
# ruff: noqa: F811

from datetime import datetime, timedelta

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import member, project_of


def test_an_editor_cannot_set_automatic_archiving(app):
    owner, _ = signed_in(app)
    editor, editor_user = signed_in(app)
    pid = project_of(owner)
    member(owner, pid, editor_user, "editor")

    refused = editor.patch(f"/api/projects/{pid}", json={"auto_archive_days": 30})
    assert refused.status_code == 403, refused.text
    assert editor.patch(f"/api/projects/{pid}", json={"archived": True}).status_code == 200  # as before
    assert owner.get(f"/api/projects/{pid}").json()["auto_archive_days"] is None


def test_the_owner_sets_bounded_days_and_sees_the_date(app):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    for bad in (13, 3651, "soon", True):
        assert owner.patch(f"/api/projects/{pid}", json={"auto_archive_days": bad}).status_code == 422, bad

    on = owner.patch(f"/api/projects/{pid}", json={"auto_archive_days": 180}).json()
    assert on["auto_archive_days"] == 180
    due = datetime.fromisoformat(on["auto_archive_at"])
    assert abs(due - (datetime.now(due.tzinfo) + timedelta(days=180))) < timedelta(minutes=5)

    off = owner.patch(f"/api/projects/{pid}", json={"auto_archive_days": None}).json()
    assert off["auto_archive_days"] is None and off["auto_archive_at"] is None


def test_an_archived_project_has_no_due_date(app):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    owner.patch(f"/api/projects/{pid}", json={"auto_archive_days": 30})
    archived = owner.patch(f"/api/projects/{pid}", json={"archived": True}).json()
    assert archived["auto_archive_days"] == 30 and archived["auto_archive_at"] is None
