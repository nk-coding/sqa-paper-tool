"""Guard (decision 2026-12-11): agent tokens may use the project's confidential papers as evidence —
link, cite, see and remove such items — but get their text only within their excerpt budget: the REST
claim views give tokens confidential evidence as address and locator, open papers' evidence with text
(the budget-charged text comes through ``list_project_claims``). Share-link guests with an editor link
see, attach and remove confidential evidence like open evidence (ADR 10), never with text."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from verify_support import SENTENCE, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import share


def _guest(app, s) -> TestClient:
    with db.connection() as conn:
        link = share.create_link(conn, s["pid"], "editor", "guests", None, str(s["owner"]["id"]))
    return TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": "Gast"})


def test_a_token_links_and_cites_confidential_items_and_sees_them_without_text(app, fakes):
    s = setup_project(app, fakes)
    secret, public = f"{s['secret']['ref']}#s:2", f"{s['paper']['ref']}#s:3"
    linked = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE, evidence=[secret, public])
    assert linked.status_code == 200, linked.text
    assert set(linked.json()["evidence"]) == {secret, public}
    claim = s["token"].get(f"/api/projects/{s['pid']}/claims").json()[0]
    by_address = {e["address"]: e for e in claim["evidence"]}
    assert by_address[secret]["confidential"] and "text" not in by_address[secret]
    assert by_address[secret]["locator"] is not None
    assert by_address[public]["text"].startswith("Attention sentence 3")
    cited = tool(s["token"], "cite_item", path="main.tex", after="We build a new tool",
                 paper=s["secret"]["ref"], item_key="s:4")
    assert cited.status_code == 200, cited.text
    removed = tool(s["token"], "remove_claim_evidence", claim=claim["id"], address=secret)
    assert removed.status_code == 200 and secret not in removed.json()["evidence"]


def test_a_guest_sees_attaches_and_removes_confidential_evidence_without_text(app, fakes):
    s = setup_project(app, fakes)
    secret = f"{s['secret']['ref']}#s:2"
    linked = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE, evidence=[secret])
    cid = linked.json()["claim"]
    guest = _guest(app, s)
    for url in (f"/api/projects/{s['pid']}/claims", f"/api/projects/{s['pid']}/verify"):
        body = guest.get(url)
        assert body.status_code == 200, body.text
        claims = body.json() if isinstance(body.json(), list) else body.json()["items"]
        evidence = [e for c in claims for e in c["evidence"]]
        assert [e["address"] for e in evidence] == [secret] and "text" not in evidence[0]
    added = guest.post(f"/api/projects/{s['pid']}/claims/{cid}/evidence",
                       json={"paper": s["secret"]["ref"], "item_key": "s:3"})
    assert added.status_code == 201, added.text
    assert all("text" not in e for e in added.json()["evidence"])
    gone = guest.delete(f"/api/projects/{s['pid']}/claims/{cid}/evidence/{s['secret']['id']}/s:2")
    assert gone.status_code == 204, gone.text
    kept = s["member"].get(f"/api/projects/{s['pid']}/claims").json()[0]["evidence"]
    assert {e["address"] for e in kept} == {f"{s['secret']['ref']}#s:3"}
