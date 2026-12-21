"""Guard (ADR 12 §6, docs/guide/verifying-claims.md "Citations in evidence"): a claim's evidence sentence
cites another work through a marker; asking from that marker's card searches the cited work (the
project's paper it matches, or one added now) with the citing sentence, its marker stripped, and the
claim's statement. The passages the judge names become evidence proposals of the claim: members see
them with their text, taking one links it as evidence (the proposal goes), a dismissed one is not
proposed again. Share-link guests start no search."""
# ruff: noqa: F811

from cited_quotes_support import cite, first_candidate_judge, run
from db_fixtures import app, temp_db  # noqa: F401
from sources_support import guest
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db

GOOD = "Attention sentence attention sentence \\cite{k2}."
TEXT = "\\documentclass{article}\n\\begin{document}\n" + GOOD + "\n\\end{document}\n"


def _claim(s) -> dict:
    return s["member"].get(f"/api/projects/{s['pid']}/claims").json()[0]


def test_the_passages_found_in_the_cited_work_are_proposed_taken_and_dismissed(app, fakes, monkeypatch):
    s = setup_project(app, fakes, text=TEXT)
    citing, cited = s["paper"], s["secret"]
    with db.connection() as conn:
        conn.execute("UPDATE papers SET doi = '10.1234/cited.work' WHERE id = %s", (cited["id"],))
    plain = cite(citing, {"title": "The cited work", "doi": "10.1234/CITED.WORK", "year": 2020})
    linked = tool(s["token"], "link_evidence", path="main.tex", quote=GOOD, evidence=[f"{citing['ref']}#s:4"])
    assert linked.status_code == 200, linked.text
    cid = _claim(s)["id"]
    seen: list[str] = []
    first_candidate_judge(monkeypatch, seen)

    url = f"/api/projects/{s['pid']}/papers/{citing['id']}/references/ref:1/quotes"
    started = s["member"].post(url, json={"sentence": "s:4", "claim_id": cid})
    assert started.status_code == 201, started.text
    body = started.json()
    assert body["added"] is False and body["paper"]["id"] == str(cited["id"])  # matched by DOI, not added
    assert body["search"]["status"] == "running"
    run(body["search"]["id"])
    assert "[1]" not in seen[0] and plain[:40] in seen[0]  # the citing sentence without its marker

    proposals = _claim(s)["proposals"]
    assert len(proposals) == 1 and proposals[0]["address"].startswith(f"{cited['ref']}#s:")
    assert proposals[0]["text"] and proposals[0]["cited_from"] == f"{citing['ref']}#s:4"
    done = s["member"].get(f"/api/projects/{s['pid']}/quote-searches/{body['search']['id']}").json()
    assert done["status"] == "done" and done["result"]["passages"][0]["key"] == proposals[0]["item_key"]

    took = s["member"].post(f"/api/projects/{s['pid']}/claims/{cid}/evidence",
                            json={"paper": cited["ref"], "item_key": proposals[0]["item_key"]})
    assert took.status_code < 300, took.text
    claim = _claim(s)
    assert claim["proposals"] == [] and proposals[0]["address"] in [e["address"] for e in claim["evidence"]]

    again = s["member"].post(url, json={"sentence": "s:4", "claim_id": cid}).json()
    run(again["search"]["id"])  # the linked passage is not proposed again
    assert _claim(s)["proposals"] == []


def test_a_dismissed_proposal_stays_away_and_guests_start_no_search(app, fakes, monkeypatch):
    s = setup_project(app, fakes, text=TEXT)
    citing, cited = s["paper"], s["secret"]
    with db.connection() as conn:
        conn.execute("UPDATE papers SET arxiv_id = '2001.00001' WHERE id = %s", (cited["id"],))
    cite(citing, {"title": "Another cited work", "arxiv": "2001.00001"})
    tool(s["token"], "link_evidence", path="main.tex", quote=GOOD, evidence=[f"{citing['ref']}#s:4"])
    cid = _claim(s)["id"]
    first_candidate_judge(monkeypatch)
    url = f"/api/projects/{s['pid']}/papers/{citing['id']}/references/ref:1/quotes"

    run(s["member"].post(url, json={"sentence": "s:4", "claim_id": cid}).json()["search"]["id"])
    proposal = _claim(s)["proposals"][0]
    gone = s["member"].post(f"/api/projects/{s['pid']}/claims/{cid}/proposals/{proposal['id']}/dismiss")
    assert gone.status_code == 204, gone.text
    run(s["member"].post(url, json={"sentence": "s:4", "claim_id": cid}).json()["search"]["id"])
    assert _claim(s)["proposals"] == []

    visitor = guest(app, s, "editor")
    refused = visitor.post(url, json={"sentence": "s:4", "claim_id": cid})
    assert refused.status_code == 403, refused.text
    assert "proposals" not in visitor.get(f"/api/projects/{s['pid']}/claims").json()[0] or \
        visitor.get(f"/api/projects/{s['pid']}/claims").json()[0]["proposals"] == []
