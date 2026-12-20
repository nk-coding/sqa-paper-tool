"""Guard: the project chat agent proposes text with its evidence per sentence; accepting the suggestion
links each sentence as a claim attributed to the agent (``created_via``/``added_via`` = ``agent``).
Accepting marks nothing as needing evidence
(test_a_needs_evidence_mark_exists_only_when_someone_sets_it.py)."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.access.common import AccessError
from sqa_papers.writing import agent, suggestions
from sqa_papers.writing.project import Who

NEW = "Prior work has shown that attention sentence models scale \\cite{k2}. We then build our tool."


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
        assert not conn.execute("SELECT 1 FROM written_statements WHERE project_id = %s",
                                (s["pid"],)).fetchone()
    claims = s["member"].get(f"/api/projects/{s['pid']}/claims").json()
    linked = [c for c in claims if c["anchor"]["quote"] == sentence]
    assert len(linked) == 1 and linked[0]["created_via"] == "agent"
    links = [(e["address"], e["added_via"]) for e in linked[0]["evidence"]]
    assert links == [(f"{s['paper']['ref']}#s:2", "agent")]
