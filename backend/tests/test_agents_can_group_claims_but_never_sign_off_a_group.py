"""Guard: agents organise validation groups, people sign them off (ADR 2 §7, §10).

Agent tokens create, rename, reorder and delete groups, assign claims and read the progress through
their tools; no agent tool and no chat tool signs a group off or revokes a sign-off, and the sign-off
routes refuse agent tokens, share-link guests, the project chat agent and members below the editor role."""
# ruff: noqa: F811

import inspect

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from groups_support import assign, call, guest, make_group, two_claims, verify
from verify_support import put_signoff, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.access.common import AccessError
from sqa_papers.access.tools import TOOLS
from sqa_papers.writing import groups
from sqa_papers.writing.project import Who


def test_no_agent_tool_or_chat_tool_signs_off_a_group():
    for spec in TOOLS.values():
        source = inspect.getsource(spec.fn)
        assert "sign_off" not in source and "groups.revoke" not in source and "signoff_state" not in source, \
            spec.name
    # access/ and chat/ never call groups.sign_off / groups.revoke: the scan in
    # test_verify_agents_can_read_but_never_set_verified.py covers them with set_review.


def test_an_agent_creates_groups_assigns_claims_and_reads_their_progress(app, fakes):
    s = two_claims(app, fakes)
    rq1 = call(s["token"], "create_validation_group", group="RQ1", description="Accuracy")
    assert rq1.status_code == 200, rq1.text
    threats = call(s["token"], "create_validation_group", group="Threats")
    assert call(s["token"], "create_validation_group", group="rq1").status_code == 409  # names are unique
    gid = rq1.json()["group"]["id"]
    assert rq1.json()["group"]["created_via"] == "token"

    done = tool(s["token"], "assign_claims_to_group", claims=[s["a"], s["b"]], group="RQ1")
    assert done.status_code == 200 and done.json()["group_id"] == gid
    moved = tool(s["token"], "update_validation_group", group=threats.json()["group"]["id"], position=0)
    assert moved.json()["group"]["position"] == 0

    listed = tool(s["token"], "list_validation_groups").json()
    assert [g["name"] for g in listed["groups"]] == ["Threats", "RQ1"]
    rq = listed["groups"][1]
    assert rq["progress"]["total"] == 2 and rq["progress"]["unverified"] == 2
    assert rq["signoff"]["status"] == "none" and listed["ungrouped"]["total"] == 0
    reviews = tool(s["token"], "list_claim_reviews", filter="all", group="RQ1").json()
    assert {i["id"] for i in reviews["items"]} == {s["a"], s["b"]} and reviews["counts"]["claims"] == 2

    assert tool(s["token"], "assign_claims_to_group", claims=[s["b"]], group=None).status_code == 200
    assert tool(s["token"], "delete_validation_group", group="RQ1").status_code == 200
    after = tool(s["token"], "list_validation_groups").json()
    assert [g["name"] for g in after["groups"]] == ["Threats"] and after["ungrouped"]["total"] == 2


def test_tokens_guests_and_commenters_cannot_sign_off_or_revoke(app, fakes):
    s = two_claims(app, fakes)
    gid = make_group(s, "RQ1")
    assign(s, gid, s["a"])
    verify(s, s["a"])
    url = f"{s['groups']}/{gid}/signoff"
    commenter, user = signed_in(app)
    with db.connection() as conn:
        conn.execute("INSERT INTO project_members (project_id, user_id, role) VALUES (%s, %s, 'commenter')",
                     (s["pid"], user["id"]))
    for client in (s["token"], guest(app, s), commenter):
        assert client.put(url, json={"note": "fine"}).status_code == 403
        assert client.delete(url).status_code == 403
    assert guest(app, s, "viewer").put(url, json={}).status_code == 403
    assert guest(app, s).post(s["groups"], json={"name": "Guests"}).status_code == 403  # guests only read
    assert guest(app, s).get(s["groups"]).status_code == 200

    signed = put_signoff(s["member"], s["groups"], gid, "RQ1 holds")
    assert signed.status_code == 200, signed.text
    assert signed.json()["signoff"]["status"] == "signed"
    assert s["token"].delete(url).status_code == 403
    seen = tool(s["token"], "list_validation_groups").json()["groups"][0]["signoff"]
    assert seen["status"] == "signed" and seen["note"] == "RQ1 holds"  # agents read it


@pytest.mark.parametrize("origin", ["agent", "token", "guest"])
def test_the_chat_agent_and_other_non_people_cannot_sign_off_in_code(app, fakes, origin):
    s = two_claims(app, fakes)
    gid = make_group(s, "RQ1")
    assign(s, gid, s["a"])
    verify(s, s["a"])
    user_id = None if origin == "guest" else str(s["owner"]["id"])
    who = Who(project_id=s["pid"], role="owner", user_id=user_id,
              token_id=s["token_id"] if origin == "token" else None, origin=origin)
    for act in (groups.sign_off, groups.revoke):
        with db.connection() as conn, pytest.raises(AccessError) as err:
            act(conn, who, gid)
        assert err.value.status == 403
