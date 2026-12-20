"""Guard: only people verify claims. Agent tokens (REST route or any agent tool), share-link guests and
the project chat agent cannot set a review state; agents read the states and the reviewers' notes (so
they can fix rejected links), and no agent tool sets them. (Needs-evidence marks are no verification:
agents set and remove them like members, test_people_and_agents_can_remove_a_needs_evidence_mark.py.)"""
# ruff: noqa: F811

import inspect
from pathlib import Path

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from verify_support import SENTENCE, put_review, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import access, chat, db
from sqa_papers.access.common import AccessError
from sqa_papers.access.tools import TOOLS
from sqa_papers.projects import share
from sqa_papers.writing import review
from sqa_papers.writing.project import Who


def _linked(s) -> str:
    out = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
               evidence=[f"{s['paper']['ref']}#s:2"])
    assert out.status_code == 200, out.text
    return out.json()["claim"]


def test_no_agent_tool_or_chat_tool_sets_a_review_state():
    for spec in TOOLS.values():
        source = inspect.getsource(spec.fn)
        assert "set_review" not in source and "review_state" not in source, spec.name
    for package in (Path(access.__file__).parent, Path(chat.__file__).parent):
        for path in package.rglob("*.py"):
            text = path.read_text()
            assert "set_review(" not in text, path
            # Signing off a validation group is the same human judgement (ADR 2 §7).
            assert "groups.sign_off(" not in text and "groups.revoke(" not in text, path


def test_tokens_and_guests_are_refused_and_read_the_note(app, fakes):
    s = setup_project(app, fakes)
    cid = _linked(s)
    url = f"/api/projects/{s['pid']}/claims/{cid}/review"
    assert s["token"].put(url, json={"state": "verified"}).status_code == 403
    with db.connection() as conn:
        link = share.create_link(conn, s["pid"], "editor", "guests", None, str(s["owner"]["id"]))
    guest = TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": "Gast"})
    assert guest.put(url, json={"state": "verified"}).status_code == 403

    rejected = put_review(s["member"], s["pid"], cid, "rejected", "Use the table instead")
    assert rejected.status_code == 200, rejected.text
    seen = tool(s["token"], "list_claim_reviews", filter="rejected").json()
    assert [(i["id"], i["review"]["note"]) for i in seen["items"]] == [(cid, "Use the table instead")]
    assert seen["counts"]["rejected"] == 1


@pytest.mark.parametrize("origin", ["agent", "token", "guest"])
def test_the_chat_agent_and_other_non_people_cannot_verify_in_code(app, fakes, origin):
    s = setup_project(app, fakes)
    cid = _linked(s)
    user_id = None if origin == "guest" else str(s["owner"]["id"])
    who = Who(project_id=s["pid"], role="owner", user_id=user_id,
              token_id=s["token_id"] if origin == "token" else None, origin=origin)
    with db.connection() as conn, pytest.raises(AccessError) as err:
        review.set_review(conn, who, cid, "verified")
    assert err.value.status == 403
