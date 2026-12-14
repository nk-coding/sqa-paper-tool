"""Guard (ADR 2 §6): the checker judges code evidence over exactly the cited lines (numbered, labelled
with kind, file and selector) and never sends a note to the judge: a claim whose evidence is notes
only is ``cannot_judge`` "notes are verified by people" without a model call, and a note beside code is
listed with that reason while the code is judged. (Images join this guard with their stream, S3: without
``LLM_VISION_MODEL`` they are people-only the same way.)"""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import claim, claim_on_sentence, setup, upload
from writing_fakes import fakes  # noqa: F401

from sqa_papers import llm
from sqa_papers.writing import link_check

CODE = ("import os\n"
        "# Attention sentence 2 is what prior work reported (a comment, not behaviour)\n"
        "def report():\n"
        "    return 'Attention sentence 2 is what prior work reported'\n"
        "print(report())\n")


def _record(monkeypatch) -> list[str]:
    seen: list[str] = []
    real = llm.chat_completion

    def spy(messages, *a, **k):
        seen.append("\n".join(str(m.get("content")) for m in messages))
        return real(messages, *a, **k)

    monkeypatch.setattr(llm, "chat_completion", spy)
    return seen


def _note(s, text: str) -> str:
    made = s["member"].post(f"/api/projects/{s['pid']}/sources/notes",
                            json={"name": "Decision", "text": text})
    assert made.status_code == 201, made.text
    return made.json()["key"]


def test_notes_alone_are_never_judged(app, fakes, monkeypatch):
    s = setup(app, fakes)
    key = _note(s, "We build a new tool, decided on 12 May.\n")
    cid = claim_on_sentence(s, [f"src:{key}#p:1"], sentence="We build a new tool.")
    seen = _record(monkeypatch)
    result = link_check.check_claim(s["pid"], cid)
    assert result["verdict"] == "cannot_judge" and "verified by people" in result["rationale"]
    assert result["items"][0]["reason"] == link_check.NOTES_BY_PEOPLE
    assert not seen


def test_code_is_judged_over_the_cited_lines_and_notes_beside_it_are_not(app, fakes, monkeypatch):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CODE, name="report.py")
    key = _note(s, "A NOTE THE JUDGE MUST NOT READ.\n")
    cid = claim_on_sentence(s, ["src:report-py#L3-L4", f"src:{key}#L1"])
    seen = _record(monkeypatch)
    result = link_check.check_claim(s["pid"], cid)
    (prompt,) = seen
    assert "(code, report.py L3-L4)" in prompt and "    4|     return" in prompt
    assert "import os" not in prompt and "NOTE THE JUDGE" not in prompt
    assert "comments and names are not evidence" in prompt
    assert result["verdict"] == "supports"
    decisive = result["decisive"]
    assert decisive["address"].startswith("src:report-py@") and decisive["selector"] == "L3-L4"
    reasons = {i["address"].split("@")[0]: i.get("reason") for i in result["items"]}
    assert reasons == {"src:report-py": None, f"src:{key}": link_check.NOTES_BY_PEOPLE}
    assert claim(s["member"], s, cid)["check"]["verdict"] == "supports"
