"""Guard (docs/develop/claim-verification.md, "Proposed evidence"): when the checker finds a link only
``partly`` supported and no item of the cited paper supports the sentence alone, an item that supports part
of it is judged together with the linked evidence; if the two support the sentence it becomes the
check's ``proposal``. The checker never attaches it. Members see it with its passage; agent tokens where
it is (no text, they read it through the paper tools); share-link guests not at all. A dismissed proposal
is never proposed again for that claim; guests cannot dismiss."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import guest
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers.access import verify
from sqa_papers.writing import link_check

GOOD = "Attention sentence attention sentence \\cite{k2}."
TEXT = "\\documentclass{article}\n\\begin{document}\n" + GOOD + "\n\\end{document}\n"


def _fake_checker(monkeypatch, ref: str) -> None:
    def judge(text, items, background=False, context=None):
        verdict = "supports" if len(items) > 1 else "partly"
        return {"verdict": verdict, "contradicted": False, "rationale": f"judged {len(items)} items",
                "decisive": None, "items": [{"address": i["address"], "relevant": True} for i in items]}

    def search(paper, file_id, claim, k=12, project_id=None, candidates=None):
        return {"label": "partially", "rationale": "covers the second half",
                "evidence": [{"key": "s:3", "address": f"{ref}#s:3", "quote": "The second half.", "page": 1,
                              "rects": []}]}

    monkeypatch.setattr(link_check, "judge", judge)
    monkeypatch.setattr(verify, "verify", search)


def _claim(s) -> dict:
    return s["member"].get(f"/api/projects/{s['pid']}/claims").json()[0]


def test_a_proposal_is_shown_by_audience_and_dismissed_for_good(app, fakes, monkeypatch):
    s = setup_project(app, fakes, text=TEXT)
    ref = s["paper"]["ref"]
    _fake_checker(monkeypatch, ref)
    linked = tool(s["token"], "link_evidence", path="main.tex", quote=GOOD, evidence=[f"{ref}#s:2"])
    assert linked.status_code == 200, linked.text
    cid = _claim(s)["id"]
    link_check.check_claim(s["pid"], cid)

    claim = _claim(s)
    proposal = claim["check"]["proposal"]
    assert claim["check"]["verdict"] == "partly" and not claim["check"]["added"]
    assert proposal["address"] == f"{ref}#s:3" and proposal["quote"] == "The second half."
    assert proposal["rationale"] == "judged 2 items"
    assert [e["address"] for e in claim["evidence"]] == [f"{ref}#s:2"]  # proposed, never attached

    listed = tool(s["token"], "list_claim_reviews", filter="all").json()
    item = next(i for i in listed["items"] if i["id"] == cid)
    assert item["check"]["proposal"]["address"] == f"{ref}#s:3"
    assert "quote" not in item["check"]["proposal"] and "rationale" not in item["check"]["proposal"]
    assert "dismiss_checker_proposal" in item["hint"]

    visitor = guest(app, s, "commenter")
    seen = visitor.get(f"/api/projects/{s['pid']}/claims").json()[0]
    assert seen["check"]["proposal"] is None
    refused = visitor.post(f"/api/projects/{s['pid']}/claims/{cid}/check/proposal/dismiss")
    assert refused.status_code == 403, refused.text

    out = tool(s["token"], "dismiss_checker_proposal", claim=cid, reason="not the point")
    assert out.status_code == 200, out.text
    assert _claim(s)["check"]["proposal"] is None
    assert _claim(s)["check"]["dismissed"] == [f"{ref}#s:3"]
    again = s["member"].post(f"/api/projects/{s['pid']}/claims/{cid}/check/proposal/dismiss")
    assert again.status_code == 404, again.text

    link_check.check_claim(s["pid"], cid)  # the same item turns up again: not proposed, not attached
    check = _claim(s)["check"]
    assert check.get("proposal") is None and check["dismissed"] == [f"{ref}#s:3"] and not check["added"]
