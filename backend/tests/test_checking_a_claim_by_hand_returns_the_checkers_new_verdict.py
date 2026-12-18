"""Guard for "Check again now" on a claim card (docs/develop/claim-verification.md, "The checker"): the
button calls ``POST …/claims/{id}/check``, which judges the claim at once, even when nothing changed
since the last check, and answers with the claim carrying its new ``check`` and status, so the card and
the Verify view show the verdict. A claim whose sentence is gone answers 409 ``orphaned`` instead of an
unchanged claim, so the button never just greys out. (The card used to call the legacy
``…/verify``, whose verdict no view shows.)"""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import SENTENCE, TEXT, setup_project
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import claims
from sqa_papers.writing.project import Who


def _claim(s) -> str:
    start = TEXT.index(SENTENCE)
    with db.connection() as conn:
        made = claims.create(conn, Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"])),
                             file_id=s["fid"], start=start, end=start + len(SENTENCE),
                             evidence_refs=[{"paper": f"{s['paper']['ref']}#s:2"}])
    return str(made["id"])


def test_check_now_answers_with_the_fresh_verdict_and_runs_again_on_request(app, fakes):
    s = setup_project(app, fakes)
    cid = _claim(s)
    url = f"/api/projects/{s['pid']}/claims/{cid}/check"
    first = s["member"].post(url)
    assert first.status_code == 200, first.text
    check = first.json()["check"]
    assert check["verdict"] in {"supports", "partly"} and not check["stale"] and check["rationale"]
    assert first.json()["status"] == {"supports": "supported", "partly": "partial"}[check["verdict"]]

    again = s["member"].post(url)
    assert again.status_code == 200, again.text
    assert again.json()["check"]["checked_at"] > check["checked_at"]  # judged again, nothing changed
    listed = {c["id"]: c for c in s["member"].get(f"/api/projects/{s['pid']}/claims").json()}
    assert listed[cid]["check"]["checked_at"] == again.json()["check"]["checked_at"]


def test_a_claim_whose_sentence_is_gone_says_so(app, fakes):
    s = setup_project(app, fakes)
    cid = _claim(s)
    fakes.docs.texts[s["fid"]] = TEXT.replace(SENTENCE, "")
    resp = s["member"].post(f"/api/projects/{s['pid']}/claims/{cid}/check")
    assert resp.status_code == 409, resp.text
    assert resp.json()["code"] == "orphaned" and "re-attach" in resp.json()["detail"]
