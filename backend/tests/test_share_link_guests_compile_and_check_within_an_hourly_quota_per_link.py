"""Guards for ADR 3 §10: all holders of one share link share ``hourly_limits.LINK_COMPILES_PER_HOUR``
new builds and ``LINK_CHECKS_PER_HOUR`` queued claim checks an hour (429 ``link_quota_exceeded`` with
Retry-After); another link and the members keep their own limits. Members' synchronous model calls
(``…/check``, ``…/verify``, ``…/suggest-evidence``) share ``USER_MODEL_CALLS_PER_HOUR`` per user
(429 ``model_rate_limited``). The counters live in the database, so every API process sees them."""
# ruff: noqa: F811

from __future__ import annotations

import uuid

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers import db, hourly_limits
from sqa_papers.builds import client, service

PDF = b"%PDF-1.5\n%%EOF\n"


def _fake_compile(project_id, engine, main, sources, timeout):
    return {"status": "success", "exit_code": 0, "duration_ms": 5, "latexmk_output": ""}, {"output.pdf": PDF}


def _change(owner, pid: str) -> None:
    name = f"n{uuid.uuid4().hex[:6]}.txt"
    assert owner.post(f"/api/projects/{pid}/files", json={"path": name, "content": name}).status_code < 300


def _guest_compile(app, pid: str, token: str):
    return TestClient(app).post(f"/api/projects/{pid}/compile", params={"share": token})


def test_all_holders_of_a_link_share_its_hourly_compiles(app, live_text, monkeypatch):
    monkeypatch.setattr(client, "compile", _fake_compile)
    monkeypatch.setattr(service, "VIEWER_MIN_INTERVAL", 0)
    monkeypatch.setattr(hourly_limits, "LINK_COMPILES_PER_HOUR", 2)
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    link, other = share_link(owner, pid, "viewer"), share_link(owner, pid, "viewer")
    for _ in range(2):
        _change(owner, pid)
        assert _guest_compile(app, pid, link["token"]).status_code == 200
    assert _guest_compile(app, pid, link["token"]).status_code == 200  # unchanged: reused, free
    _change(owner, pid)
    refused = _guest_compile(app, pid, link["token"])
    assert refused.status_code == 429 and refused.json()["code"] == hourly_limits.LINK_QUOTA_CODE
    assert 0 < int(refused.headers["retry-after"]) <= hourly_limits.WINDOW_SECONDS
    assert _guest_compile(app, pid, other["token"]).status_code == 200  # each link has its own
    _change(owner, pid)
    assert owner.post(f"/api/projects/{pid}/compile").status_code == 200  # members are not counted


def test_a_signed_in_holder_counts_against_the_link_too(app, live_text, monkeypatch):
    monkeypatch.setattr(client, "compile", _fake_compile)
    monkeypatch.setattr(service, "VIEWER_MIN_INTERVAL", 0)
    monkeypatch.setattr(hourly_limits, "LINK_COMPILES_PER_HOUR", 1)
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    token = share_link(owner, pid, "viewer")["token"]
    stranger, _ = signed_in(app)
    assert stranger.post(f"/api/projects/{pid}/compile", params={"share": token}).status_code == 200
    _change(owner, pid)
    assert _guest_compile(app, pid, token).json()["code"] == hourly_limits.LINK_QUOTA_CODE


def test_guests_queue_claim_checks_within_the_links_hourly_allowance(app, live_text, monkeypatch):
    monkeypatch.setattr(hourly_limits, "LINK_CHECKS_PER_HOUR", 1)
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    guest = TestClient(app, headers={"X-Share-Token": share_link(owner, pid, "commenter")["token"]})
    first = guest.post(f"/api/projects/{pid}/verify/check")
    assert first.status_code == 202 and first.json()["job_id"]
    assert guest.post(f"/api/projects/{pid}/verify/check").json() == {"job_id": None}  # already queued
    with db.connection() as conn:
        conn.execute("DELETE FROM jobs WHERE payload->>'project_id' = %s", (pid,))
    refused = guest.post(f"/api/projects/{pid}/verify/check")
    assert refused.status_code == 429 and refused.json()["code"] == hourly_limits.LINK_QUOTA_CODE
    with db.connection() as conn:  # a refused request leaves no job behind
        assert not conn.execute("SELECT 1 FROM jobs WHERE payload->>'project_id' = %s", (pid,)).fetchone()
    assert owner.post(f"/api/projects/{pid}/verify/check").status_code == 202


def test_members_synchronous_model_calls_are_limited_per_user(app, live_text, monkeypatch):
    from sqa_papers.writing import claim_check, link_check

    monkeypatch.setattr(hourly_limits, "USER_MODEL_CALLS_PER_HOUR", 2)
    monkeypatch.setattr(claim_check, "run", lambda project_id, claim_id: {})
    monkeypatch.setattr(claim_check, "suggest", lambda project_id, claim_id: [])
    monkeypatch.setattr(link_check, "check_claim", lambda project_id, claim_id: None)
    owner, _, project = owner_with_project(app)
    pid, claim = project["id"], uuid.uuid4()
    assert owner.post(f"/api/projects/{pid}/claims/{claim}/verify").status_code == 200
    assert owner.post(f"/api/projects/{pid}/claims/{claim}/suggest-evidence").status_code == 200
    for path in ("verify", "suggest-evidence", "check"):
        refused = owner.post(f"/api/projects/{pid}/claims/{claim}/{path}")
        assert refused.status_code == 429 and refused.json()["code"] == hourly_limits.USER_LIMIT_CODE
    other, _, other_project = owner_with_project(app)  # another user keeps their own allowance
    assert other.post(f"/api/projects/{other_project['id']}/claims/{claim}/verify").status_code == 200


def test_the_counter_forgets_actions_older_than_an_hour(app, live_text):
    subject = str(uuid.uuid4())
    with db.connection() as conn:
        conn.execute("INSERT INTO usage_events (bucket, subject, at)"
                     " VALUES ('t', %s, now() - interval '61 minutes')", (subject,))
        hourly_limits.take(conn, "t", subject, 1, code="c", what="test")
    with db.connection() as conn:
        assert hourly_limits.used(conn, "t", subject)[0] == 1
        try:
            hourly_limits.take(conn, "t", subject, 1, code="c", what="test")
        except hourly_limits.LimitExceeded as exc:
            assert exc.status == 429 and exc.code == "c" and 3500 < exc.retry_after <= 3600
        else:
            raise AssertionError("the second action within the hour must be refused")

