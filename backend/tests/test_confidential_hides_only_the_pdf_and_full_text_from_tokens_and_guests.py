"""Guard (ADR 10, 2026-12-20): "confidential" protects a paper's PDF and its full text, nothing else.
An agent token and a share-link guest both list the confidential paper, read its BibTeX entry and see it
as claim evidence by address; the token reads the checker's rationale of a claim citing it (when the
rationale quotes none of the evidence), the guest reads no paper text at all (no rationale, no item
text: answer 2). Both are refused its PDF, and the token its full text."""
# ruff: noqa: F811

import json

from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from verify_support import SENTENCE, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import share
from sqa_papers.writing import refs

RATIONALE = "The cited sentence reports the same finding as the claim."


def _setup(app, fakes) -> dict:
    s = setup_project(app, fakes)
    with db.connection() as conn:
        added = refs.add(conn, s["pid"], user_id=str(s["owner"]["id"]), paper_id=str(s["secret"]["id"]))
        s["key"] = added["key"]
        link = share.create_link(conn, s["pid"], "viewer", "guests", None, str(s["owner"]["id"]))
    s["guest"] = TestClient(app, headers={"X-Share-Token": link["token"]})
    s["address"] = f"{s['secret']['ref']}#s:2"
    linked = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE, evidence=[s["address"]])
    assert linked.status_code == 200, linked.text
    s["cid"] = linked.json()["claim"]
    [claim] = s["member"].get(f"/api/projects/{s['pid']}/claims").json()
    result = {"verdict": "supports", "rationale": RATIONALE, "items": []}
    with db.connection() as conn:
        conn.execute("UPDATE claims SET check_result = %s::jsonb, check_fingerprint = %s, checked_at = now() "
                     "WHERE id = %s", (json.dumps(result), claim["fingerprint"], s["cid"]))
    return s


def test_tokens_and_guests_see_everything_about_a_confidential_paper_but_its_content(app, fakes):
    s = _setup(app, fakes)
    base = f"/api/projects/{s['pid']}"
    for api in (s["token"], s["guest"]):
        assert str(s["secret"]["id"]) in {p["id"] for p in api.get(f"{base}/papers").json()}
        assert api.get(f"{base}/papers/{s['secret']['id']}").status_code == 200
        assert s["key"] in {e["key"] for e in api.get(f"{base}/bib").json()}
        assert api.get(f"{base}/papers/{s['secret']['id']}/bibtex").status_code == 200
        [claim] = api.get(f"{base}/claims").json()
        assert [e["address"] for e in claim["evidence"]] == [s["address"]]
        assert claim["check"]["verdict"] == "supports"
    [seen] = s["token"].get(f"{base}/claims").json()
    assert seen["check"]["rationale"] == RATIONALE  # quotes none of the confidential evidence
    [guest_view] = s["guest"].get(f"{base}/claims").json()
    assert "rationale" not in guest_view["check"] and "text" not in guest_view["evidence"][0]
    reviews = tool(s["token"], "list_claim_reviews", filter="all").json()
    assert s["address"] in next(i for i in reviews["items"] if i["id"] == s["cid"])["evidence"]


def test_tokens_and_guests_never_get_its_pdf_or_full_text(app, fakes):
    s = _setup(app, fakes)
    base = f"/api/projects/{s['pid']}/papers/{s['secret']['id']}"
    for api in (s["token"], s["guest"]):
        assert api.get(f"{base}/pdf").status_code == 403
    assert s["guest"].get(f"{base}/structure").status_code == 403
    for name in ("get_paper_text", "get_paper_pdf"):
        refused = tool(s["token"], name, paper=s["secret"]["ref"])
        assert refused.status_code == 403 and refused.json()["code"] == "confidential"
