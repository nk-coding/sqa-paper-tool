"""Guard (ADR 12 §7, docs/develop/agent-parity.md): what a member does from a reference card, an agent
token does with ``find_cited_quotes`` (scope projects:write) and follows with ``get_cited_quotes``; the
proposals it finds for a claim appear in ``list_claim_reviews`` and are taken with ``add_claim_evidence``
or dismissed with ``dismiss_evidence_proposal``. The cited work here is confidential: the search result
and the proposals name passages by address only, and reading one goes through ``get_passage``, charged
against the token's excerpt budget (ADR 10)."""
# ruff: noqa: F811

from cited_quotes_support import cite, first_candidate_judge, run
from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db

GOOD = "Attention sentence attention sentence \\cite{k2}."
TEXT = "\\documentclass{article}\n\\begin{document}\n" + GOOD + "\n\\end{document}\n"


def _used(paper_id: str) -> int:
    with db.connection() as conn:
        row = conn.execute("SELECT coalesce(sum(chars_returned), 0) AS n FROM audit_log WHERE paper_id = %s",
                           (paper_id,)).fetchone()
    return int(row["n"])


def test_a_token_finds_proposes_and_reads_the_cited_passages_within_the_caps(app, fakes, monkeypatch):
    s = setup_project(app, fakes, text=TEXT)
    citing, secret = s["paper"], s["secret"]
    with db.connection() as conn:
        conn.execute("UPDATE papers SET doi = '10.1234/secret.work' WHERE id = %s", (secret["id"],))
    cite(citing, {"title": "The confidential cited work", "doi": "10.1234/secret.work"})
    assert tool(s["token"], "link_evidence", path="main.tex", quote=GOOD,
                evidence=[f"{citing['ref']}#s:4"]).status_code == 200
    cid = s["member"].get(f"/api/projects/{s['pid']}/claims").json()[0]["id"]
    first_candidate_judge(monkeypatch)

    found = tool(s["token"], "find_cited_quotes", paper=citing["ref"], sentence="s:4", reference="ref:1",
                 claim=cid)
    assert found.status_code == 200, found.text
    search = found.json()["search"]
    assert found.json()["paper"]["id"] == str(secret["id"]) and search["status"] == "running"
    run(search["id"])

    got = tool(s["token"], "get_cited_quotes", search=search["id"])
    assert got.status_code == 200, got.text
    passages = got.json()["search"]["passages"]
    assert passages and passages[0]["address"].startswith(f"{secret['ref']}#s:")
    assert all(set(p) == {"address", "page", "score"} for p in passages)  # no text of the confidential work

    listed = tool(s["token"], "list_claim_reviews", filter="all").json()
    item = next(i for i in listed["items"] if i["id"] == cid)
    assert [p["address"] for p in item["proposals"]] == [passages[0]["address"]]
    assert "text" not in item["proposals"][0] and "dismiss_evidence_proposal" in item["hint"]
    raw = s["token"].get(f"/api/projects/{s['pid']}/claims").json()[0]
    assert all(p["text"] is None for p in raw["proposals"])  # the REST claim list: no text either

    before = _used(str(secret["id"]))
    key = passages[0]["address"].split("#", 1)[1]
    read = tool(s["token"], "get_passage", paper=secret["ref"], item=key)
    assert read.status_code == 200, read.text
    assert _used(str(secret["id"])) > before  # charged against the excerpt budget

    dismissed = tool(s["token"], "dismiss_evidence_proposal", claim=cid, proposal=item["proposals"][0]["id"])
    assert dismissed.status_code == 200, dismissed.text
    assert s["member"].get(f"/api/projects/{s['pid']}/claims").json()[0]["proposals"] == []
