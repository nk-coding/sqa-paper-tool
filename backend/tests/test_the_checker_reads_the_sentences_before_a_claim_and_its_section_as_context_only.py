"""Guard: the checker judges a claim with the context a reader has. Before the CLAIM line its prompt
names the SECTION the claim stands in and the sentences before it in its paragraph (at most two, never
across a blank line or a heading), so a claim that starts "It …" can be understood; the system prompt
says the context is only for reading and the claim alone is judged. A claim on part of a sentence also
gets the whole SENTENCE as context. Only the prompt's structure is asserted (mock LLM)."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import llm
from sqa_papers.writing import link_check

CLAIM = "It's what prior work reported as attention sentence 2 \\cite{k2}."
TEXT = ("\\documentclass{article}\n\\begin{document}\n\\section{Related \\emph{work}}\\label{sec:rw}\n"
        "An older paragraph that is not context.\n\n"
        "First sentence of the paragraph. NOTE replays production traffic. Attention is our topic. " + CLAIM
        + " A sentence after the claim.\n\\end{document}\n")


def _prompts(monkeypatch) -> list[list[dict]]:
    seen: list[list[dict]] = []
    real = llm.chat_completion

    def record(messages, **kw):
        seen.append(messages)
        return real(messages, **kw)

    monkeypatch.setattr(llm, "chat_completion", record)
    return seen


def _user(seen: list[list[dict]]) -> str:
    judge = [m for m in seen if "VERIFY_JUDGE" in m[0]["content"]]
    assert judge, "the judge was not asked"
    return judge[0][1]["content"]


def _check(s, quote: str, monkeypatch) -> tuple[str, str]:
    out = tool(s["token"], "link_evidence", path="main.tex", quote=quote,
               evidence=[f"{s['paper']['ref']}#s:2"])
    assert out.status_code == 200, out.text
    seen = _prompts(monkeypatch)
    link_check.check_claim(s["pid"], out.json()["claim"])
    return seen[0][0]["content"], _user(seen)


def test_the_judge_reads_the_section_and_the_sentences_before_the_claim(app, fakes, monkeypatch):
    s = setup_project(app, fakes, text=TEXT)
    system, user = _check(s, CLAIM, monkeypatch)
    lines = user.split("\n")
    claim_at = next(i for i, line in enumerate(lines) if line.startswith("CLAIM: "))
    assert lines[:claim_at] == [
        "SECTION: Related work",
        "CONTEXT (not judged): NOTE replays production traffic. Attention is our topic.",
    ]
    assert lines[claim_at].startswith("CLAIM: It's what prior work reported")
    assert "older paragraph" not in user and "A sentence after" not in user
    assert "judge the CLAIM alone" in system and "not the context" in system


def test_a_claim_on_part_of_a_sentence_gets_the_whole_sentence_as_context(app, fakes, monkeypatch):
    s = setup_project(app, fakes, text=TEXT)
    _system, user = _check(s, "what prior work reported as attention sentence 2", monkeypatch)
    lines = user.split("\n")
    assert lines[2] == ("SENTENCE (the claim is part of it; the rest is context): It's what prior work "
                        "reported as attention sentence 2 [cite: k2].")
    assert lines[3] == "CLAIM: what prior work reported as attention sentence 2"
