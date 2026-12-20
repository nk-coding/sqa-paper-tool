"""Guard (2026-12-20): a claim whose review it moved on from (``changed``) says why. ``review.changed``
names whether the sentence changed (``text``) and which evidence was added, removed or cited in a new
version since (``evidence``), compared with the evidence keys the review log row of that review kept.
It stays ``changed`` and uncounted as verified either way; an evidence-only change is re-confirmed in
one step (the same state and note on the new fingerprint). The Verify counts tell people's states
(``reviewed_verified``) apart from current ones (``verified``) and count evidence-only changes."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import SENTENCE, put_review, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers.writing.review_changes import evidence_diff


def _claim(s, client=None) -> dict:
    return (client or s["member"]).get(f"/api/projects/{s['pid']}/claims").json()[0]


def _verified_with_more_evidence(app, fakes) -> tuple[dict, str]:
    s = setup_project(app, fakes)
    cid = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
               evidence=[f"{s['paper']['ref']}#s:2"]).json()["claim"]
    assert put_review(s["member"], s["pid"], cid).status_code == 200
    more = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
                evidence=[f"{s['paper']['ref']}#s:3"])
    assert more.status_code == 200 and more.json()["claim"] == cid
    return s, cid


def test_an_evidence_only_change_names_the_added_item_and_is_reconfirmed_in_one_step(app, fakes):
    s, cid = _verified_with_more_evidence(app, fakes)
    review = _claim(s)["review"]
    added = f"{s['paper']['ref']}#s:3"
    assert review["status"] == "changed" and review["state"] == "verified"
    assert review["changed"] == {"text": False, "evidence": [{"address": added, "change": "added"}]}
    reviews = tool(s["token"], "list_claim_reviews", filter="all").json()
    entry = next(i for i in reviews["items"] if i["id"] == cid)
    assert entry["review"]["changed"]["text"] is False
    counts = reviews["counts"]
    assert counts["verified"] == 0 and counts["reviewed_verified"] == 1
    assert counts["changed_evidence_only"] == 1
    again = put_review(s["member"], s["pid"], cid, "verified")
    assert again.status_code == 200 and again.json()["review"]["status"] == "verified"
    assert "changed" not in _claim(s)["review"]


def test_a_text_change_says_so(app, fakes):
    s, cid = _verified_with_more_evidence(app, fakes)
    text = fakes.docs.texts[s["fid"]]
    fakes.docs.texts[s["fid"]] = text.replace("prior work reported", "prior work claimed")
    changed = _claim(s)["review"]["changed"]
    assert changed["text"] is True and [e["change"] for e in changed["evidence"]] == ["added"]
    assert tool(s["token"], "list_claim_reviews", filter="all").json()["counts"]["changed_evidence_only"] == 0


def test_the_evidence_diff_tells_added_removed_and_new_versions():
    before = ["p1#s:1=aaa", "p1#s:2=aaa", "src:x=111", "src:x=222"]
    after = ["p1#s:1=bbb", "p1#s:3=bbb", "src:x=111", "src:x=333"]
    assert evidence_diff(before, after) == [("p1#s:1", "new_version"), ("src:x", "new_version"),
                                            ("p1#s:2", "removed"), ("p1#s:3", "added")]
    assert evidence_diff(before, list(reversed(before))) == []
