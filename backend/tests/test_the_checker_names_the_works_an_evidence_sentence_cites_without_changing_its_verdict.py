"""Guard (ADR 12 §8, docs/guide/verifying-claims.md "Citations in evidence"): an evidence sentence that
itself cites another work ("as shown in [1]") reaches the checker's judge with a CITES line naming that
work ("[1] = Smith et al., 2020, <title>"), and the check result lists it with the project paper it is.
The verdict is the same as without the marker data: the system prompt says the line does not change the
label. Members and agent tokens (evidence not confidential) see the list; share-link guests do not."""
# ruff: noqa: F811

from cited_quotes_support import cite
from db_fixtures import app, temp_db  # noqa: F401
from sources_support import guest
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db, llm
from sqa_papers.writing import link_check

GOOD = "Attention sentence attention sentence \\cite{k2}."
TEXT = "\\documentclass{article}\n\\begin{document}\n" + GOOD + "\n\\end{document}\n"
REFERENCE = {"authors": ["Ada Smith", "Bo Jones", "Cy Lee"], "title": "A secondary work on attention",
             "year": 2020, "doi": "10.1234/secondary"}


def _judge_prompts(monkeypatch) -> list[list[dict]]:
    seen: list[list[dict]] = []
    real = llm.chat_completion

    def record(messages, **kw):
        if "VERIFY_JUDGE" in messages[0]["content"]:
            seen.append(messages)
        return real(messages, **kw)

    monkeypatch.setattr(llm, "chat_completion", record)
    return seen


def _check(s) -> dict:
    return s["member"].get(f"/api/projects/{s['pid']}/claims").json()[0]["check"]


def test_the_checker_names_the_works_an_evidence_sentence_cites_without_changing_its_verdict(
        app, fakes, monkeypatch):
    s = setup_project(app, fakes, text=TEXT)
    citing, cited = s["paper"], s["secret"]
    with db.connection() as conn:
        conn.execute("UPDATE papers SET doi = '10.1234/secondary' WHERE id = %s", (cited["id"],))
    cite(citing, REFERENCE)
    linked = tool(s["token"], "link_evidence", path="main.tex", quote=GOOD, evidence=[f"{citing['ref']}#s:4"])
    assert linked.status_code == 200, linked.text
    cid = linked.json()["claim"]
    seen = _judge_prompts(monkeypatch)

    link_check.check_claim(s["pid"], cid)
    system, user = seen[-1][0]["content"], seen[-1][1]["content"]
    assert "CITES: [1] = Smith et al., 2020, A secondary work on attention" in user
    assert "does not change the label" in system
    check = _check(s)
    in_project = {"paper_id": str(cited["id"]), "ref": cited["ref"]}
    assert [(c["marker"], c["name"], c["address"], c["in_project"]) for c in check["cites"]] == [
        ("[1]", "Smith et al., 2020", f"{citing['ref']}#s:4", in_project)]

    agent = tool(s["token"], "list_project_claims").json()["claims"][0]["check"]
    assert [c["ref_key"] for c in agent["cites"]] == ["ref:1"]
    reviews = tool(s["token"], "list_claim_reviews", filter="all").json()
    brief = next(i for i in reviews["items"] if i["id"] == cid)["check"]
    assert brief["cites"] == [{"evidence": f"{citing['ref']}#s:4", "marker": "[1]",
                               "name": "Smith et al., 2020", "in_project": cited["ref"]}]
    visitor = guest(app, s, "editor").get(f"/api/projects/{s['pid']}/claims").json()[0]
    assert not (visitor.get("check") or {}).get("cites")

    with db.connection() as conn:  # the same sentence without its marker data: same verdict, no list
        conn.execute("DELETE FROM item_citations WHERE file_id = %s", (citing["current_file_id"],))
    link_check.check_claim(s["pid"], cid)
    assert "CITES:" not in seen[-1][1]["content"]
    again = _check(s)
    assert again["verdict"] == check["verdict"] and not again.get("cites")
