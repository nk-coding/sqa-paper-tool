"""Guard (ADR 2 §3, decision 2026-12-14 "follow the latest version"): evidence follows a source's new
head. A cited span that only moved advances silently (new version and selector, same fingerprint, the
review stays ``verified``); a cited span whose content changed advances too, keeps the previous
version and selector for the diff, and the claim shows ``changed``. Identical bytes make no version.
The review log keeps the source key the decision saw (``claim_review_log.evidence``).
Notes follow by lines and paragraphs the same way."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import CODE, claim, claim_on_sentence, setup, upload, verify
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db

INSERTED = "# a header line\n# another one\n" + CODE


def _evidence(s, cid) -> dict:
    (item,) = [e for e in claim(s["member"], s, cid)["evidence"] if e["type"] == "source"]
    return item


def test_a_moved_span_follows_silently_and_a_changed_one_shows_changed(app, fakes):
    s = setup(app, fakes)
    first = upload(s["member"], s["pid"], CODE)
    assert first.status_code == 201, first.text
    v1 = first.json()["head"]["version"]
    cid = claim_on_sentence(s, ["src:eval-py#L3-L4"])
    item = _evidence(s, cid)
    assert item["address"] == f"src:eval-py@{v1}#L3-L4" and item["text"].startswith("line 3 of")
    assert item["locator"] == {"kind": "lines", "start": 3, "end": 4}
    verify(s, cid)
    fingerprint = claim(s["member"], s, cid)["fingerprint"]
    with db.connection() as conn:
        seen = conn.execute("SELECT evidence FROM claim_review_log WHERE claim_id = %s", (cid,)).fetchone()
    assert [k.split("=")[0] for k in seen["evidence"]] == [f"src:{item['source_id']}"]

    again = upload(s["member"], s["pid"], CODE, key="eval-py")
    assert again.status_code == 201 and again.json()["new_version"] is False

    moved = upload(s["member"], s["pid"], INSERTED, key="eval-py").json()
    item = _evidence(s, cid)
    assert item["address"] == f"src:eval-py@{moved['head']['version']}#L5-L6" and item["state"] == "current"
    assert item["prev_version"] is None and moved["head"]["seq"] == 2
    after = claim(s["member"], s, cid)
    assert after["fingerprint"] == fingerprint and after["review"]["status"] == "verified"

    rewritten = INSERTED.replace("line 4 of", "line four of")
    edited = upload(s["member"], s["pid"], rewritten, key="eval-py").json()
    item = _evidence(s, cid)
    assert item["address"] == f"src:eval-py@{edited['head']['version']}#L5-L6"
    assert (item["prev_version"], item["prev_selector"]) == (moved["head"]["version"], "L5-L6")
    assert "line four of" in item["text"]
    assert claim(s["member"], s, cid)["review"]["status"] == "changed"


def test_an_edit_elsewhere_in_the_source_leaves_the_claim_alone(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CODE)
    cid = claim_on_sentence(s, ["src:eval-py#L2"])
    verify(s, cid)
    upload(s["member"], s["pid"], CODE.replace("line 6 of", "the last line of"), key="eval-py")
    assert claim(s["member"], s, cid)["review"]["status"] == "verified"


def test_note_paragraphs_follow_when_a_paragraph_is_added_before_them(app, fakes):
    s = setup(app, fakes)
    made = s["member"].post(f"/api/projects/{s['pid']}/sources/notes",
                            json={"name": "Meeting 12 May", "text": "We decided A.\n\nThe tool runs B.\n"})
    assert made.status_code == 201, made.text
    key = made.json()["key"]
    cid = claim_on_sentence(s, [f"src:{key}#p:2"])
    verify(s, cid)
    saved = s["member"].put(f"/api/projects/{s['pid']}/sources/{key}/note",
                            json={"text": "Agenda.\n\nWe decided A.\n\nThe tool runs B.\n"})
    assert saved.status_code == 200 and saved.json()["new_version"] is True
    item = _evidence(s, cid)
    assert item["selector"] == "p:3" and item["text"] == "The tool runs B."
    assert claim(s["member"], s, cid)["review"]["status"] == "verified"
