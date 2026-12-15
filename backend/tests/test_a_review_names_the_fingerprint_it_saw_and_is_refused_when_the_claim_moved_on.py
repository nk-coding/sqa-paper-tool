"""Guard (ADR 3 §6, review M3a): verifying or rejecting a claim names the claim fingerprint the person
saw (``claim.fingerprint``). Without it the request is invalid (422); when the sentence or the evidence
changed in between, the server answers 409 ``moved`` and records nothing, so an edit just before the
reviewer's click is never recorded as verified. Resetting to ``unverified`` needs no fingerprint."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import SENTENCE, setup_project, tool
from writing_fakes import fakes  # noqa: F401


def _claim(s, cid: str) -> dict:
    return next(c for c in s["member"].get(f"/api/projects/{s['pid']}/claims").json() if c["id"] == cid)


def test_a_review_of_text_that_changed_since_it_was_shown_is_refused(app, fakes):
    s = setup_project(app, fakes)
    cid = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
               evidence=[f"{s['paper']['ref']}#s:2"]).json()["claim"]
    url = f"/api/projects/{s['pid']}/claims/{cid}/review"
    seen = _claim(s, cid)["fingerprint"]
    assert s["member"].put(url, json={"state": "verified"}).status_code == 422

    text = fakes.docs.texts[s["fid"]]
    fakes.docs.texts[s["fid"]] = text.replace("prior work reported", "prior work never reported")
    late = s["member"].put(url, json={"state": "verified", "fingerprint": seen})
    assert late.status_code == 409 and late.json()["code"] == "moved", late.text
    assert _claim(s, cid)["review"]["state"] == "unverified"
    assert s["member"].get(url + "/history").json() == []

    now = _claim(s, cid)["fingerprint"]
    rejected = s["member"].put(url, json={"state": "rejected", "note": "no", "fingerprint": now})
    assert rejected.status_code == 200, rejected.text
    assert s["member"].put(url, json={"state": "unverified"}).status_code == 200


def test_text_added_around_the_anchored_span_or_in_its_comments_moves_the_claim(app, fakes):
    s = setup_project(app, fakes)
    span = "prior work reported"
    cid = tool(s["token"], "link_evidence", path="main.tex", quote=span,
               evidence=[f"{s['paper']['ref']}#s:2"]).json()["claim"]
    before = _claim(s, cid)["fingerprint"]
    text = fakes.docs.texts[s["fid"]]
    fakes.docs.texts[s["fid"]] = text.replace("reported \\cite", "reported, wrongly, \\cite")
    negated = _claim(s, cid)
    assert negated["anchor"]["quote"] == span and negated["fingerprint"] != before
    fakes.docs.texts[s["fid"]] = text.replace("\\cite{k2}.", "\\cite{k2}. % TODO")
    assert _claim(s, cid)["fingerprint"] == before  # a comment after the sentence is not part of it
    fakes.docs.texts[s["fid"]] = text.replace("reported \\cite{k2}.", "reported % not\n\\cite{k2}.")
    assert _claim(s, cid)["fingerprint"] != before
