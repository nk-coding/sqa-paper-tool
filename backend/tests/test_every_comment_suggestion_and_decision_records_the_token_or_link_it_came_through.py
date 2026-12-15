"""Guard (ADR 3 §9, review M4): attribution cannot be forged or lost.

- Every comment, thread, resolution, suggestion and decision records the agent token or share link it
  came through; a token's suggestion is ``author_kind = agent`` also through REST.
- A guest may not take a member's display name or username; ``GET /members`` gives guests names only.
- A version label is one line of printable text (a newline would add trailers to the commit)."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from groups_support import guest
from verify_support import setup_project
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import share


def _row(sql: str, *args):
    with db.connection() as conn:
        return conn.execute(sql, args).fetchone()


def test_token_and_guest_writes_record_what_they_came_through(app, fakes):
    s = setup_project(app, fakes)
    base = f"/api/projects/{s['pid']}"
    made = s["token"].post(f"{base}/threads", json={"file_id": s["fid"], "start": 0, "end": 5, "body": "Hm"})
    assert made.status_code == 201, made.text
    thread = made.json()["id"]
    row = _row("SELECT token_id, share_link_id FROM comment_threads WHERE id = %s", thread)
    assert str(row["token_id"]) == s["token_id"]
    comment = _row("SELECT token_id FROM comments WHERE thread_id = %s", thread)
    assert str(comment["token_id"]) == s["token_id"]
    assert s["token"].post(f"{base}/threads/{thread}/resolve").status_code == 200
    resolved = _row("SELECT resolved_token_id FROM comment_threads WHERE id = %s", thread)
    assert str(resolved["resolved_token_id"]) == s["token_id"]

    sug = s["token"].post(f"{base}/suggestions", json={"file_id": s["fid"], "start": 0, "end": 5,
                                                      "replacement": "\\documentclass"})
    assert sug.status_code == 201, sug.text
    row = _row("SELECT author_kind, token_id FROM suggestions WHERE id = %s", sug.json()["id"])
    assert row["author_kind"] == "agent" and str(row["token_id"]) == s["token_id"]

    visitor = guest(app, s, "commenter")
    by_link = visitor.post(f"{base}/threads/{thread}/comments", json={"body": "Agreed"})
    assert by_link.status_code == 201, by_link.text
    assert _row("SELECT share_link_id FROM comments WHERE thread_id = %s AND body = 'Agreed'",
                thread)["share_link_id"] is not None
    rejected = s["member"].post(f"{base}/suggestions/{sug.json()['id']}/reject")
    assert rejected.status_code == 200, rejected.text
    row = _row("SELECT decided_by, decided_token_id FROM suggestions WHERE id = %s", sug.json()["id"])
    assert row["decided_by"] and row["decided_token_id"] is None


def test_a_guest_cannot_take_a_members_name_and_sees_member_names_only(app, fakes):
    s = setup_project(app, fakes)
    with db.connection() as conn:
        link = share.create_link(conn, s["pid"], "viewer", "guests", None, str(s["owner"]["id"]))
    url = f"/api/projects/{s['pid']}"
    for taken in (s["owner"]["display_name"], s["owner"]["username"].upper()):
        posing = TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": taken})
        refused = posing.get(url)
        assert refused.status_code == 409 and refused.json()["code"] == "guest_name_taken", refused.text
    honest = TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": "Gast"})
    members = honest.get(f"{url}/members")
    assert members.status_code == 200, members.text
    assert members.json() and all(set(m) == {"display_name"} for m in members.json())
    assert "user_id" in s["member"].get(f"{url}/members").json()[0]


def test_a_version_label_is_one_printable_line(app, fakes):
    s = setup_project(app, fakes)
    url = f"/api/projects/{s['pid']}/versions"
    for label in ("Draft\nCo-authored-by: Boss <b@x>", "Draft\r", "a\x00b", "a b"):
        assert s["member"].post(url, json={"label": label}).status_code == 422, label
