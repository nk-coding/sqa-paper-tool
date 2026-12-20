"""Guard: the Verify queue and the agents' claim reviews never widen what a caller may see. They show
exactly the evidence the caller's claims view shows (share-link guests: no confidential papers; agent
tokens: all of them, text only of open ones), the checker's decisive item only when that evidence is
visible, never the checker's rationale or quotes to guests, and to agent tokens only for current results
of claims whose evidence is all non-confidential (decision 2026-12-11; a rationale that quotes no
confidential evidence: test_tokens_read_a_checker_rationale_on_confidential_evidence_only_when_it_quotes_
none_of_it.py). Only members run the internal checker."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb
from verify_support import SENTENCE, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import share
from sqa_papers.writing import claims
from sqa_papers.writing.project import Who

RATIONALE = "The checker read attention sentence 2 closely"


def _setup(app, fakes):
    s = setup_project(app, fakes)
    start = fakes.docs.texts[s["fid"]].index(SENTENCE)
    secret = f"{s['secret']['ref']}#s:2"
    with db.connection() as conn:
        claim = claims.create(conn, Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"])),
                              file_id=s["fid"], start=start, end=start + len(SENTENCE),
                              evidence_refs=[{"paper": secret}, {"paper": f"{s['paper']['ref']}#s:2"}])
        result = {"verdict": "supports", "rationale": RATIONALE, "added": [secret],
                  "decisive": {"address": secret, "page": 1, "rects": [], "quote": RATIONALE},
                  "items": [{"address": secret, "relevant": True, "rationale": RATIONALE}]}
        conn.execute("UPDATE claims SET check_result = %s WHERE id = %s", (Jsonb(result), claim["id"]))
        link = share.create_link(conn, s["pid"], "editor", "guests", None, str(s["owner"]["id"]))
    s["guest"] = TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": "Gast"})
    return s, str(claim["id"]), secret


@pytest.mark.parametrize("caller", ["token", "guest"])
def test_externals_get_their_claims_view_and_no_checker_text(app, fakes, caller):
    s, cid, secret = _setup(app, fakes)
    api = s[caller]
    allowed = {e["address"] for e in api.get(f"/api/projects/{s['pid']}/claims").json()[0]["evidence"]}
    queue = api.get(f"/api/projects/{s['pid']}/verify")
    assert queue.status_code == 200, queue.text
    item = next(i for i in queue.json()["items"] if i["id"] == cid)
    assert {e["address"] for e in item["evidence"]} == allowed
    assert (item["check"]["decisive"] is None) == (secret not in allowed)
    assert item["check"]["added"] == [a for a in [secret] if a in allowed]
    assert RATIONALE not in str(queue.json())
    if caller == "guest":
        assert secret not in str(queue.json()) and s["secret"]["ref"] not in str(queue.json())
    else:
        reviews = tool(api, "list_claim_reviews", filter="all").json()
        entry = next(i for i in reviews["items"] if i["id"] == cid)
        assert set(entry["evidence"]) == allowed and RATIONALE not in str(reviews)
        assert secret in allowed  # tokens see confidential evidence (as address and locator)
    assert api.post(f"/api/projects/{s['pid']}/claims/{cid}/check").status_code == 403


def test_members_see_the_confidential_evidence_and_the_rationale(app, fakes):
    s, cid, secret = _setup(app, fakes)
    queue = s["member"].get(f"/api/projects/{s['pid']}/verify")
    assert queue.status_code == 200, queue.text
    item = next(i for i in queue.json()["items"] if i["id"] == cid)
    assert secret in {e["address"] for e in item["evidence"]}
    assert item["check"]["rationale"] == RATIONALE and item["check"]["decisive"]["address"] == secret
    assert item["context"]["line"] == 3 and any(SENTENCE in ln["text"] for ln in item["context"]["lines"])


def _queued(client, s, cid) -> dict:
    return next(i for i in client.get(f"/api/projects/{s['pid']}/verify").json()["items"] if i["id"] == cid)


def test_tokens_read_the_rationale_of_claims_on_open_papers_only(app, fakes):
    s, cid, secret = _setup(app, fakes)
    with db.connection() as conn:
        conn.execute("DELETE FROM claim_evidence WHERE claim_id = %s AND paper_id = %s",
                     (cid, s["secret"]["id"]))
        conn.execute("UPDATE claims SET check_fingerprint = NULL WHERE id = %s", (cid,))
    assert RATIONALE not in str(_queued(s["token"], s, cid))  # stale: may speak about the item that left
    claim = s["member"].get(f"/api/projects/{s['pid']}/claims").json()[0]
    with db.connection() as conn:
        conn.execute("UPDATE claims SET check_fingerprint = %s WHERE id = %s", (claim["fingerprint"], cid))
    assert _queued(s["token"], s, cid)["check"]["rationale"] == RATIONALE
    items = tool(s["token"], "list_claim_reviews", filter="all").json()["items"]
    entry = next(i for i in items if i["id"] == cid)
    assert entry["check"]["rationale"] == RATIONALE  # the agent learns why a link fails
    assert RATIONALE not in str(_queued(s["guest"], s, cid))
