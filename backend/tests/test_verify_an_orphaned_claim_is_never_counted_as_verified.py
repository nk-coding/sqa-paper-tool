"""Guard: a claim whose sentence was deleted (anchor orphaned) has nothing left to review
(docs/develop/claim-verification.md, "Fingerprint and changed since verified"). Whatever its stored
state, its status is ``orphaned``: not counted as verified, listed only under ``orphaned`` and ``open``,
not reviewable (409) and shown to agents with a hint to re-attach it. Re-attached to the same wording,
the stored review holds again."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import claims
from sqa_papers.writing.project import Who

FIRST = "Line one states that wombats dig burrows \\cite{k2}."
LAST = "Line two states that wombats reach 70.2 km per day \\cite{k2}."
TEXT = f"\\documentclass{{article}}\n\\begin{{document}}\n{FIRST}\n{LAST}"


def _verified_claims(s, fakes) -> list[str]:
    who = Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"]))
    out = []
    with db.connection() as conn:
        for line in (FIRST, LAST):
            start = TEXT.index(line)
            made = claims.create(conn, who, file_id=s["fid"], start=start, end=start + len(line))
            out.append(str(made["id"]))
    for cid in out:
        done = s["member"].put(f"/api/projects/{s['pid']}/claims/{cid}/review", json={"state": "verified"})
        assert done.status_code == 200, done.text
    return out


def _verify(s, flt="all") -> dict:
    got = s["member"].get(f"/api/projects/{s['pid']}/verify", params={"filter": flt})
    assert got.status_code == 200, got.text
    return got.json()


def test_a_verified_claim_whose_sentence_was_deleted_is_orphaned_not_verified(app, fakes):
    s = setup_project(app, fakes, text=TEXT)
    kept, gone = _verified_claims(s, fakes)
    assert _verify(s)["counts"]["done"] == 2
    fakes.docs.texts[s["fid"]] = TEXT[:TEXT.index(LAST)]

    listed = {c["id"]: c for c in s["member"].get(f"/api/projects/{s['pid']}/claims").json()}
    assert listed[gone]["review"]["status"] == "orphaned" and listed[gone]["review"]["state"] == "verified"
    assert listed[kept]["review"]["status"] == "verified"
    counts = _verify(s)["counts"]
    wanted = {"done": 1, "claims": 2, "verified": 1, "orphaned": 1, "open": 1}
    assert {k: counts[k] for k in wanted} == wanted
    assert [i["id"] for i in _verify(s, "verified")["items"]] == [kept]
    assert [i["id"] for i in _verify(s, "orphaned")["items"]] == [gone]
    assert _verify(s, "orphaned")["items"][0]["context"] is None

    url = f"/api/projects/{s['pid']}/claims/{gone}/review"
    assert s["member"].put(url, json={"state": "verified"}).status_code == 409
    assert s["member"].put(url, json={"state": "rejected", "note": "x"}).status_code == 409

    reviews = tool(s["token"], "list_claim_reviews", filter="orphaned").json()
    [item] = reviews["items"]
    assert item["review"]["status"] == "orphaned" and "reattach_claim" in item["hint"]
    assert reviews["counts"]["done"] == 1


def test_reattached_to_the_same_wording_the_stored_review_holds_again(app, fakes):
    s = setup_project(app, fakes, text=TEXT)
    _kept, gone = _verified_claims(s, fakes)
    fakes.docs.texts[s["fid"]] = TEXT[:TEXT.index(LAST)]
    assert _verify(s)["counts"]["orphaned"] == 1
    fakes.docs.texts[s["fid"]] = TEXT
    moved = tool(s["token"], "reattach_claim", claim=gone, path="main.tex", quote=LAST)
    assert moved.status_code == 200, moved.text
    claim = next(i for i in _verify(s)["items"] if i["id"] == gone)
    assert claim["review"]["status"] == "verified" and _verify(s)["counts"]["done"] == 2
