"""Guard (decision 2026-12-20, docs/develop/claim-verification.md "Needs-evidence marks"): nothing marks
text as needing evidence on its own. An agent token writing literature sentences (cited or not) leaves
no mark and the checker classifies nothing; a mark exists only when a member (``POST …/statements``,
with an optional note) or an agent (``mark_needs_evidence``) sets it. It is listed in Verify (filter
``unsupported``) with its note and who set it; the same passage marked again is the same mark. An
archive made before migration 038 brings none of the automatically recorded statements along."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import mark_body, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.projects.archive.hooks import HOOKS
from sqa_papers.writing import link_check

CLAIMED = "Recent studies show that transformers dominate machine translation benchmarks."
CITED = "Earlier work reported the same for attention sentence models \\cite{k2}."


def _marks(client, pid: str) -> list[dict]:
    queue = client.get(f"/api/projects/{pid}/verify", params={"filter": "unsupported"}).json()
    return [i for i in queue["items"] if i["type"] == "statement"]


def test_an_agents_literature_sentences_are_not_marked_on_their_own(app, fakes):
    s = setup_project(app, fakes)
    edited = tool(s["token"], "edit_project_file", path="main.tex", find="We build a new tool.",
                  replace=f"{CLAIMED} {CITED} We build a new tool.")
    assert edited.status_code == 200, edited.text
    assert "classified" not in link_check.check_project(s["pid"], background=False)
    with db.connection() as conn:
        assert not conn.execute("SELECT 1 FROM written_statements WHERE project_id = %s",
                                (s["pid"],)).fetchone()
    assert _marks(s["member"], s["pid"]) == []
    assert tool(s["token"], "list_claim_reviews", filter="unsupported").json()["counts"]["unsupported"] == 0


def test_a_member_marks_a_passage_with_a_note(app, fakes):
    s = setup_project(app, fakes)
    body = mark_body(s["fid"], "We build a new tool.", "Which study says so?")
    made = s["member"].post(f"/api/projects/{s['pid']}/statements", json=body)
    assert made.status_code == 201, made.text
    assert made.json()["existing"] is False
    [listed] = _marks(s["member"], s["pid"])
    assert listed["sentence"] == "We build a new tool." and listed["note"] == "Which study says so?"
    assert listed["written_via"] == "user" and listed["set_by"]["display_name"]
    again = s["member"].post(f"/api/projects/{s['pid']}/statements", json=body)
    assert again.json()["existing"] is True and again.json()["id"] == listed["id"]
    assert len(_marks(s["member"], s["pid"])) == 1


def test_an_agent_marks_a_passage_with_the_tool(app, fakes):
    s = setup_project(app, fakes)
    tool(s["token"], "edit_project_file", path="main.tex", find="We build a new tool.", replace=CLAIMED)
    made = tool(s["token"], "mark_needs_evidence", path="main.tex", quote=CLAIMED, note="no source yet")
    assert made.status_code == 200, made.text
    assert made.json()["sentence"] == CLAIMED and made.json()["existing"] is False
    seen = tool(s["token"], "list_claim_reviews", filter="unsupported").json()
    [item] = [i for i in seen["items"] if i["type"] == "statement"]
    assert (item["id"], item["note"], item["written_via"]) == (made.json()["statement"], "no source yet",
                                                               "token")
    assert seen["counts"]["unsupported"] == 1
    missing = tool(s["token"], "mark_needs_evidence", path="main.tex", quote="not in the file")
    assert not missing.is_success, missing.text  # the quote must occur once, as for add_comment


def test_an_archive_from_before_the_marks_drops_its_recorded_statements():
    old = {"id": "x", "project_id": "p", "anchor_id": "a", "written_via": "token", "state": "literature",
           "reason": "cites", "checked_at": None, "dismissed_by": None, "dismissed_at": None}
    assert HOOKS["written_statements"](old, None) is None
    mark = {"id": "x", "project_id": "p", "anchor_id": "a", "written_via": "user", "note": "why?"}
    assert HOOKS["written_statements"](mark, None) == mark
