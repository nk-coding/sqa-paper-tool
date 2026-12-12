"""Guard: sentences agents write are linked or flagged. The project chat agent proposes text with
its evidence per sentence; accepting the suggestion links each sentence as a claim attributed to the
agent (``created_via``/``added_via`` = ``agent``). A literature statement an agent token writes
without evidence is listed as an unsupported statement until evidence is linked to it; a person can
dismiss it, agents cannot."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.access.common import AccessError
from sqa_papers.writing import agent, link_check, statements, suggestions
from sqa_papers.writing.project import Who

NEW = "Prior work has shown that attention sentence models scale \\cite{k2}. We then build our tool."
CLAIMED = "Recent studies show that transformers dominate machine translation benchmarks."


def test_an_accepted_chat_suggestion_links_the_agents_evidence(app, fakes):
    s = setup_project(app, fakes)
    chat_agent = Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"]), origin="agent")
    person = Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"]))
    sentence = NEW.split(". ")[0] + "."
    with db.connection() as conn:
        sug = agent.propose_edit(conn, chat_agent, "main.tex", "We build a new tool.", NEW,
                                 evidence=[{"sentence": sentence, "address": f"{s['paper']['ref']}#s:2"}])
        with pytest.raises(AccessError):
            agent.propose_edit(conn, chat_agent, "main.tex", "We build a new tool.", NEW,
                               evidence=[{"sentence": "not in the text", "address": "x#s:1"}])
    with db.connection() as conn:
        assert suggestions.accept(conn, person, str(sug["id"])) == "accepted"
    claims = s["member"].get(f"/api/projects/{s['pid']}/claims").json()
    linked = [c for c in claims if c["anchor"]["quote"] == sentence]
    assert len(linked) == 1 and linked[0]["created_via"] == "agent"
    links = [(e["address"], e["added_via"]) for e in linked[0]["evidence"]]
    assert links == [(f"{s['paper']['ref']}#s:2", "agent")]


def test_a_token_written_literature_statement_without_evidence_is_flagged(app, fakes):
    s = setup_project(app, fakes)
    edited = tool(s["token"], "edit_project_file", path="main.tex", find="We build a new tool.",
                  replace=CLAIMED + " We build a new tool.")
    assert edited.status_code == 200, edited.text
    link_check.check_project(s["pid"], background=False)
    open_ = tool(s["token"], "list_claim_reviews", filter="unsupported").json()["items"]
    flagged = [i for i in open_ if i["type"] == "statement"]
    assert [i["sentence"] for i in flagged] == [CLAIMED]  # "We build …" is about the authors' own work

    with db.connection() as conn, pytest.raises(AccessError):
        statements.dismiss(conn, Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"]),
                                     token_id=s["token_id"], origin="token"), flagged[0]["id"])
    linked = tool(s["token"], "link_evidence", path="main.tex", quote=CLAIMED,
                  evidence=[f"{s['paper']['ref']}#s:4"])
    assert linked.status_code == 200, linked.text
    assert not [i for i in tool(s["token"], "list_claim_reviews", filter="unsupported").json()["items"]
                if i["type"] == "statement"]


def test_people_dismiss_a_flagged_statement(app, fakes):
    s = setup_project(app, fakes)
    tool(s["token"], "edit_project_file", path="main.tex", find="We build a new tool.", replace=CLAIMED)
    link_check.check_project(s["pid"], background=False)
    queue = s["member"].get(f"/api/projects/{s['pid']}/verify", params={"filter": "unsupported"}).json()
    sid = next(i["id"] for i in queue["items"] if i["type"] == "statement")
    assert s["token"].post(f"/api/projects/{s['pid']}/statements/{sid}/dismiss").status_code == 403
    assert s["member"].post(f"/api/projects/{s['pid']}/statements/{sid}/dismiss").status_code == 204
    queue = s["member"].get(f"/api/projects/{s['pid']}/verify", params={"filter": "unsupported"}).json()
    assert not [i for i in queue["items"] if i["type"] == "statement"]
