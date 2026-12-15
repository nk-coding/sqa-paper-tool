"""Guards for ADR 3 §4: only owners create edit links (editors create view and comment links), every
link expires after at most ``share.LINK_DAYS`` days and can be renewed (owner, or the creator of a
view or comment link), the list names each link's creator, and removing or demoting a member
revokes the links they created."""
# ruff: noqa: F811

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import share


def _with_editor(app, role: str = "editor"):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    member, user = signed_in(app)
    assert owner.put(f"/api/projects/{pid}/members/{user['id']}", json={"role": role}).status_code == 200
    return owner, member, user, pid


def _opens(app, token: str, pid: str) -> bool:
    return TestClient(app).get(f"/api/projects/{pid}/files", params={"share": token}).status_code == 200


def _days_left(link: dict) -> float:
    expires = datetime.fromisoformat(link["expires_at"])
    return (expires - datetime.now(UTC)) / timedelta(days=1)


def test_editors_create_view_and_comment_links_but_only_owners_create_edit_links(app, live_text):
    owner, member, _, pid = _with_editor(app)
    for role in ("viewer", "commenter"):
        assert member.post(f"/api/projects/{pid}/share-links", json={"role": role}).status_code == 201
    refused = member.post(f"/api/projects/{pid}/share-links", json={"role": "editor"})
    assert refused.status_code == 403 and refused.json()["code"] == "forbidden"
    assert owner.post(f"/api/projects/{pid}/share-links", json={"role": "editor"}).status_code == 201


def test_every_link_expires_after_thirty_days_at_most(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    assert share.LINK_DAYS == 30
    default = share_link(owner, pid, "viewer")
    assert share.LINK_DAYS - 0.01 < _days_left(default) <= share.LINK_DAYS
    short = owner.post(f"/api/projects/{pid}/share-links", json={"role": "viewer", "expires_days": 3}).json()
    assert 2.9 < _days_left(short) <= 3
    too_long = owner.post(f"/api/projects/{pid}/share-links", json={"role": "viewer", "expires_days": 31})
    assert too_long.status_code == 422


def test_the_list_names_each_links_creator_and_who_may_renew_it(app, live_text):
    owner, member, user, pid = _with_editor(app)
    mine = share_link(member, pid, "commenter")
    theirs = share_link(owner, pid, "viewer")
    rows = {r["id"]: r for r in member.get(f"/api/projects/{pid}/share-links").json()}
    assert rows[mine["id"]]["created_by"] == str(user["id"])
    assert rows[mine["id"]]["created_by_name"] == user["display_name"]
    assert rows[mine["id"]]["renewable"] and not rows[theirs["id"]]["renewable"]
    assert all(r["renewable"] for r in owner.get(f"/api/projects/{pid}/share-links").json())


def test_renewing_starts_the_thirty_days_again_and_revives_an_expired_link(app, live_text):
    owner, member, _, pid = _with_editor(app)
    link = share_link(member, pid, "viewer")
    with db.connection() as conn:
        conn.execute("UPDATE project_share_links SET expires_at = now() - interval '1 minute' WHERE id = %s",
                     (link["id"],))
    assert not _opens(app, link["token"], pid)
    renewed = member.post(f"/api/projects/{pid}/share-links/{link['id']}/renew")
    assert renewed.status_code == 200 and _days_left(renewed.json()) > share.LINK_DAYS - 0.01
    assert _opens(app, link["token"], pid)
    edit = share_link(owner, pid, "editor")
    assert member.post(f"/api/projects/{pid}/share-links/{edit['id']}/renew").status_code == 403
    assert owner.post(f"/api/projects/{pid}/share-links/{edit['id']}/renew").status_code == 200
    assert owner.delete(f"/api/projects/{pid}/share-links/{link['id']}").status_code == 204
    assert owner.post(f"/api/projects/{pid}/share-links/{link['id']}/renew").status_code == 409


def test_an_editor_cannot_renew_a_view_link_someone_else_created(app, live_text):
    owner, member, _, pid = _with_editor(app)
    link = share_link(owner, pid, "viewer")
    assert member.post(f"/api/projects/{pid}/share-links/{link['id']}/renew").status_code == 403


def test_demoting_or_removing_a_member_revokes_the_links_they_created(app, live_text):
    owner, member, user, pid = _with_editor(app)
    first = share_link(member, pid, "viewer")
    owners_link = share_link(owner, pid, "viewer")
    member_url = f"/api/projects/{pid}/members/{user['id']}"
    put = owner.put(member_url, json={"role": "editor"})
    assert put.status_code == 200 and _opens(app, first["token"], pid)  # same role: links stay
    assert owner.put(member_url, json={"role": "commenter"}).status_code == 200
    assert not _opens(app, first["token"], pid) and _opens(app, owners_link["token"], pid)
    assert owner.put(member_url, json={"role": "editor"}).status_code == 200
    second = share_link(member, pid, "commenter")
    assert owner.delete(f"/api/projects/{pid}/members/{user['id']}").status_code == 204
    assert not _opens(app, second["token"], pid) and _opens(app, owners_link["token"], pid)
    revoked = {r["id"] for r in owner.get(f"/api/projects/{pid}/share-links").json() if r["revoked_at"]}
    assert revoked == {first["id"], second["id"]}


def test_existing_links_without_expiry_get_thirty_days_from_the_migration(app, live_text):
    sql = (db.MIGRATIONS_DIR / "021_share_link_expiry_and_usage_events.sql").read_text()
    assert "greatest(created_at, now()) + interval '30 days'" in sql
    with db.connection() as conn:
        col = conn.execute("SELECT is_nullable FROM information_schema.columns WHERE"
                           " table_name = 'project_share_links' AND column_name = 'expires_at'").fetchone()
    assert col["is_nullable"] == "NO"
