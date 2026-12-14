"""The background link checker judges every due claim first (chat), then searches the cited papers of
the claims whose link does not hold (one embedding request for all their sentences, then the
reranks), then asks for the verdicts on what it found (chat): three model switches per run however
many claims, where checking claim by claim switched three times per claim. The outcome is unchanged:
the wrong links are still fixed from the cited paper."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

from db_fixtures import app, temp_db  # noqa: F401
from llm_load_support import CHAT, EMBED, RERANK, three_models
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db, llm_trace
from sqa_papers.writing import link_check

SENTENCES = [f"Attention sentence attention sentence {w} \\cite{{k2}}." for w in ("alpha", "beta", "gamma")]
TEXT = "\\documentclass{article}\n\\begin{document}\n" + "\n".join(SENTENCES) + "\n\\end{document}\n"


def test_the_claim_checker_groups_its_model_requests_by_model(app, fakes, monkeypatch):
    s = setup_project(app, fakes, text=TEXT)
    with db.connection() as conn:
        conn.execute("UPDATE items SET text = 'Completely unrelated wording about gardens' "
                     "WHERE file_id = %s AND key = 's:5'", (s["paper"]["current_file_id"],))
    for sentence in SENTENCES:  # every link points at the unrelated sentence
        out = tool(s["token"], "link_evidence", path="main.tex", quote=sentence,
                   evidence=[f"{s['paper']['ref']}#s:5"])
        assert out.status_code == 200, out.text
    with three_models(monkeypatch), llm_trace.listen() as seen:
        assert link_check.check_project(s["pid"], background=False)["checked"] == 3
    assert [(role, model) for role, model, _n in seen] == (
        [("chat", CHAT)] * 3 + [("embed", EMBED)] + [("rerank", RERANK)] * 3 + [("chat", CHAT)] * 3)
    assert seen[3][2] == 3  # the three sentences in one embedding request
    claims = s["member"].get(f"/api/projects/{s['pid']}/claims").json()
    assert [c["check"]["verdict"] for c in claims] == ["supports"] * 3
    assert all(c["check"]["previous"] == "does_not_support" and c["check"]["added"] for c in claims)
