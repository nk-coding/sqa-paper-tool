"""Guard: addressing a check by editing the manuscript gets a new check. An edit of a claim's passage,
or of the sentences before it that the checker reads as context, makes that claim — and no other —
due: its check shows ``stale`` (the views say "re-checking…"), the debounced sweep queues the project,
the job announces the claims it is on (a ``claims`` event with ``check: running``) and stores the new
verdict. Renaming the section re-checks nothing, and a verdict stored before the context was recorded
is not re-checked for a context edit (no mass re-check of old claims)."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db, worker
from sqa_papers.writing import link_check

FIRST = "Attention sentence attention sentence alpha \\cite{k2}."
SECOND = "Attention sentence attention sentence beta \\cite{k2}."
TEXT = ("\\documentclass{article}\n\\begin{document}\n\\section{Background}\n"
        "Transformers changed the field. " + FIRST + "\n\nA new paragraph starts. " + SECOND
        + "\n\\end{document}\n")


def _due(pid: str) -> list[str]:
    with db.connection() as conn:
        return link_check.due_claims(conn, pid)


def _run_sweep(pid: str) -> None:
    """The edit (or link) was a minute ago, after the last sweep: past the debounce."""
    with db.connection() as conn:
        conn.execute("UPDATE projects SET claims_changed_at = now() - interval '1 minute', "
                     "updated_at = now() - interval '1 minute', "
                     "claims_checked_at = now() - interval '2 minutes' WHERE id = %s", (pid,))
    assert pid in link_check.sweep_once()
    while worker.run_one([link_check.JOB]):
        pass


def _setup(app, fakes) -> tuple[dict, str, str]:
    s = setup_project(app, fakes, text=TEXT)
    ids = []
    for quote in (FIRST, SECOND):
        out = tool(s["token"], "link_evidence", path="main.tex", quote=quote,
                   evidence=[f"{s['paper']['ref']}#s:2"])
        assert out.status_code == 200, out.text
        ids.append(out.json()["claim"])
    _run_sweep(s["pid"])
    assert _due(s["pid"]) == []
    return s, ids[0], ids[1]


def _checks(s) -> dict[str, dict]:
    return {c["id"]: c["check"] for c in s["member"].get(f"/api/projects/{s['pid']}/claims").json()}


def _edit(fakes, s, old: str, new: str) -> None:
    """Replace ``old`` by text of the same length (the fake anchors keep their offsets)."""
    assert len(old) == len(new)
    fakes.docs.texts[s["fid"]] = fakes.docs.texts[s["fid"]].replace(old, new)


def test_an_edit_of_the_passage_rechecks_only_that_claim(app, fakes):
    s, first, second = _setup(app, fakes)
    _edit(fakes, s, "sentence beta", "sentence zeta")
    assert _due(s["pid"]) == [second]
    assert {k: v["stale"] for k, v in _checks(s).items()} == {first: False, second: True}
    fakes.events.sent.clear()
    _run_sweep(s["pid"])
    running = [d["claim_id"] for _p, kind, d in fakes.events.sent
               if kind == "claims" and d.get("check") == "running"]
    assert running == [second]
    assert _due(s["pid"]) == [] and not _checks(s)[second]["stale"]


def test_an_edit_of_the_sentence_before_the_claim_rechecks_it(app, fakes):
    s, first, _second = _setup(app, fakes)
    _edit(fakes, s, "Transformers changed the field.", "Transformers altered the field.")
    assert _due(s["pid"]) == [first]
    _run_sweep(s["pid"])
    assert _due(s["pid"]) == []


def test_renaming_the_section_rechecks_nothing(app, fakes):
    s, _first, _second = _setup(app, fakes)
    _edit(fakes, s, "\\section{Background}", "\\section{Foundation}")
    assert _due(s["pid"]) == []


def test_a_verdict_from_before_the_context_was_recorded_is_not_rechecked_for_a_context_edit(app, fakes):
    s, first, _second = _setup(app, fakes)
    with db.connection() as conn:
        conn.execute("UPDATE claims SET check_result = check_result - 'context_fp' WHERE project_id = %s",
                     (s["pid"],))
    _edit(fakes, s, "Transformers changed the field.", "Transformers altered the field.")
    assert _due(s["pid"]) == []
    _edit(fakes, s, "sentence alpha", "sentence delta")
    assert _due(s["pid"]) == [first]
