"""Guard: linking evidence makes the project due for the link checker; after the debounce the sweep
queues a ``claim_check`` job and the worker stores the verdict (mock LLM) with its rationale and
decisive evidence. A link that does not hold is fixed from the cited paper: the checker attaches
supporting evidence as its own change (``added_via = checker``). An unchanged claim is not judged
again; a changed one is."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db, worker
from sqa_papers.writing import link_check

GOOD = "Attention sentence attention sentence \\cite{k2}."
TEXT = "\\documentclass{article}\n\\begin{document}\n" + GOOD + "\nWe build a tool.\n\\end{document}\n"


def _quiet(pid: str) -> None:
    with db.connection() as conn:
        conn.execute("UPDATE projects SET claims_changed_at = now() - interval '1 minute', "
                     "updated_at = now() - interval '1 minute' WHERE id = %s", (pid,))


def _run_due(pid: str) -> None:
    _quiet(pid)
    assert pid in link_check.sweep_once()
    assert link_check.sweep_once() == []  # taken once
    while worker.run_one([link_check.JOB]):
        pass


def _claim(s) -> dict:
    return s["member"].get(f"/api/projects/{s['pid']}/claims").json()[0]


def test_a_supporting_link_is_judged_supports_after_the_debounce(app, fakes):
    s = setup_project(app, fakes, text=TEXT)
    out = tool(s["token"], "link_evidence", path="main.tex", quote=GOOD,
               evidence=[f"{s['paper']['ref']}#s:2"])
    assert out.status_code == 200, out.text
    assert out.json()["check"] is None
    assert link_check.sweep_once() == []  # still within the debounce
    _run_due(s["pid"])
    check = _claim(s)["check"]
    assert check["verdict"] == "supports" and not check["stale"] and check["rationale"]
    assert check["decisive"]["address"] == f"{s['paper']['ref']}#s:2" and check["decisive"]["page"] == 1
    assert _claim(s)["status"] == "supported"

    with db.connection() as conn:
        assert link_check.due_claims(conn, s["pid"]) == []
    text = fakes.docs.texts[s["fid"]]
    fakes.docs.texts[s["fid"]] = text.replace("attention sentence \\cite", "attentive senses \\cite")
    with db.connection() as conn:
        due = link_check.due_claims(conn, s["pid"])
    assert due == [_claim(s)["id"]]
    assert _claim(s)["check"]["stale"]


def test_a_wrong_link_is_fixed_from_the_cited_paper_as_the_checkers_change(app, fakes):
    s = setup_project(app, fakes, text=TEXT)
    with db.connection() as conn:
        conn.execute("UPDATE items SET text = 'Completely unrelated wording about gardens' "
                     "WHERE file_id = %s AND key = 's:5'", (s["paper"]["current_file_id"],))
    out = tool(s["token"], "link_evidence", path="main.tex", quote=GOOD,
               evidence=[f"{s['paper']['ref']}#s:5"])
    assert out.status_code == 200, out.text
    _run_due(s["pid"])
    claim = _claim(s)
    check = claim["check"]
    assert check["verdict"] == "supports" and check["previous"] == "does_not_support", check
    assert check["added"] and check["added"][0] in {e["address"] for e in claim["evidence"]}
    by_via = {e["address"]: e["added_via"] for e in claim["evidence"]}
    assert by_via[f"{s['paper']['ref']}#s:5"] == "token" and by_via[check["added"][0]] == "checker"
    assert not check["stale"]  # the checker's own addition is part of what it judged
