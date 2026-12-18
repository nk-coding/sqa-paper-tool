"""Guard: a citation supports the words it is attached to, not the whole sentence. In "To show that NOTE
can be used to evaluate architectural methods, we apply chaos engineering [10]: it injects production
faults into a running system and checks an invariant, here convergence." the cite backs "chaos
engineering" and what it is; applying it to NOTE and the invariant being convergence are the authors'
own. The checker's prompt shows each cite as a ``[cite: key]`` marker where it stands, tells the judge
to judge only what the marker is attached to (with this example) and asks it to name the part it
checked in ``checked``, which is stored with the verdict. Asserted on the prompt's structure and the
stored field, not on what a model would answer (the answer is scripted)."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

import json

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import llm
from sqa_papers.writing import link_check

SENTENCE = ("To show that NOTE can be used to evaluate architectural methods, we apply chaos "
            "engineering~\\cite{k2}: it injects production faults into a running system and checks an "
            "invariant, here convergence.")
TEXT = ("\\documentclass{article}\n\\begin{document}\n\\section{Evaluation}\n"
        "We evaluate NOTE on a replicated store. " + SENTENCE + "\n\\end{document}\n")
CHECKED = "chaos engineering: it injects production faults into a running system"


def _scripted(monkeypatch, answer: dict) -> list[list[dict]]:
    seen: list[list[dict]] = []

    def judge(messages, **_kw):
        seen.append(messages)
        return json.dumps(answer)

    monkeypatch.setattr(llm, "chat_completion", judge)
    return seen


def _check(app, fakes, monkeypatch, answer: dict) -> tuple[list[list[dict]], dict]:
    s = setup_project(app, fakes, text=TEXT)
    out = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
               evidence=[f"{s['paper']['ref']}#s:2"])
    assert out.status_code == 200, out.text
    seen = _scripted(monkeypatch, answer)
    result = link_check.check_claim(s["pid"], out.json()["claim"])
    return seen, result


def test_the_prompt_marks_the_citation_where_it_stands_and_scopes_the_judgement(app, fakes, monkeypatch):
    seen, _result = _check(app, fakes, monkeypatch, {"label": "supported", "checked": CHECKED,
                                                     "evidence": ["E1"], "rationale": "E1 defines it."})
    system, user = " ".join(seen[0][0]["content"].split()), seen[0][1]["content"]
    claim = next(line for line in user.split("\n") if line.startswith("CLAIM: "))
    assert claim == ("CLAIM: To show that NOTE can be used to evaluate architectural methods, we apply chaos "
                     "engineering [cite: k2]: it injects production faults into a running system and checks "
                     "an invariant, here convergence.")
    assert "CONTEXT (not judged): We evaluate NOTE on a replicated store." in user
    # The rule: a citation supports the words it is attached to; the rest is the authors' own.
    assert "[cite: <keys>] markers" in system
    assert "A citation supports only the words it is attached to" in system
    assert "need not appear in the evidence" in system
    assert "Without a marker, judge the whole claim" in system
    assert '"checked": "<the words of the claim you judged, verbatim>"' in system
    assert "we apply chaos engineering [cite: k10]: it injects" in system  # the worked example


def test_the_part_the_judge_checked_is_stored_with_the_verdict(app, fakes, monkeypatch):
    _seen, result = _check(app, fakes, monkeypatch, {"label": "supported", "checked": CHECKED,
                                                     "evidence": ["E1"], "rationale": "E1 defines it."})
    assert result["verdict"] == "supports" and result["checked"] == CHECKED


def test_numbers_outside_the_checked_part_do_not_hold_the_verdict_back():
    assert link_check.checked_scope("chaos engineering [cite: k2]: it injects faults",
                                    "we apply chaos engineering: it injects faults in 3 of 5 runs") \
        == "chaos engineering: it injects faults"
    assert link_check.checked_scope("something the claim does not say", "in 3 of 5 runs") == "in 3 of 5 runs"
    assert link_check.checked_scope(None, "in 3 of 5 runs") == "in 3 of 5 runs"
