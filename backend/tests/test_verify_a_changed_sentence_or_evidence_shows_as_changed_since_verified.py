"""Guard: a person's verdict on a claim holds for exactly the sentence and evidence they reviewed.
The review stores a fingerprint (normalised sentence text + evidence item keys); when the sentence is
rewritten or the evidence set changes, the claim shows as ``changed`` until someone reviews it
again. Whitespace and line breaks alone are not a change. Who and when are recorded."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import SENTENCE, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers.writing import review


def test_the_fingerprint_ignores_whitespace_but_not_words_or_evidence():
    base = review.fingerprint("A  sentence\n about~X.", ["p#s:1", "p#s:2"])
    assert base == review.fingerprint("A sentence about X.", ["p#s:2", "p#s:1"])
    assert base != review.fingerprint("A sentence about Y.", ["p#s:1", "p#s:2"])
    assert base != review.fingerprint("A sentence about X.", ["p#s:1"])


def _claim(s, client=None):
    listed = (client or s["member"]).get(f"/api/projects/{s['pid']}/claims")
    assert listed.status_code == 200, listed.text
    return listed.json()[0]


def test_verified_turns_changed_when_evidence_or_sentence_changes(app, fakes):
    s = setup_project(app, fakes)
    linked = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
                  evidence=[f"{s['paper']['ref']}#s:2"])
    assert linked.status_code == 200, linked.text
    cid = linked.json()["claim"]
    url = f"/api/projects/{s['pid']}/claims/{cid}/review"
    done = s["member"].put(url, json={"state": "verified"})
    assert done.status_code == 200, done.text
    assert done.json()["review"]["status"] == "verified"
    assert done.json()["review"]["by"]["id"] == str(s["owner"]["id"]) and done.json()["review"]["at"]

    more = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
                evidence=[f"{s['paper']['ref']}#s:3"])
    assert more.status_code == 200 and more.json()["claim"] == cid
    assert _claim(s)["review"] == {**_claim(s)["review"], "state": "verified", "status": "changed"}

    s["member"].put(url, json={"state": "rejected", "note": "s:3 is about something else"})
    assert _claim(s)["review"]["status"] == "rejected"
    text = fakes.docs.texts[s["fid"]]
    fakes.docs.texts[s["fid"]] = text.replace("prior work reported", "prior work claimed")
    claim = _claim(s)
    assert claim["review"]["status"] == "changed" and claim["review"]["note"] == "s:3 is about something else"

    history = s["member"].get(url + "/history").json()
    assert [h["state"] for h in history] == ["rejected", "verified"]
