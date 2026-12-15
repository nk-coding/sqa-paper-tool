"""Guard (ADR 3 §6, review M3e): claims and validation groups are deleted softly. A deleted claim leaves
every view, but its row and review log stay (who verified or rejected what, and who deleted it), so
deleting and re-creating a claim cannot shed a rejection. Deleting a claim needs the editor role (REST
and the ``delete_claim`` tool alike); a commenter is refused. The checker's ``status`` is written only
by the checker job: ``PATCH …/claims/{id}`` refuses it."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from verify_support import SENTENCE, put_review, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db


def _linked(s) -> str:
    out = tool(s["token"], "link_evidence", path="main.tex", quote=SENTENCE,
               evidence=[f"{s['paper']['ref']}#s:2"])
    assert out.status_code == 200, out.text
    return out.json()["claim"]


def _commenter(app, s):
    client, user = signed_in(app)
    with db.connection() as conn:
        conn.execute("INSERT INTO project_members (project_id, user_id, role) VALUES (%s, %s, 'commenter')",
                     (s["pid"], user["id"]))
    return client


def test_a_deleted_claim_leaves_the_views_but_keeps_its_row_and_review_log(app, fakes):
    s = setup_project(app, fakes)
    cid = _linked(s)
    url = f"/api/projects/{s['pid']}/claims/{cid}"
    assert put_review(s["member"], s["pid"], cid, "rejected", "wrong paper").status_code == 200
    assert _commenter(app, s).delete(url).status_code == 403
    assert s["member"].delete(url).status_code == 204

    assert [c["id"] for c in s["member"].get(f"/api/projects/{s['pid']}/claims").json()] == []
    assert s["member"].get(url + "/review/history").status_code == 404
    assert tool(s["token"], "list_project_claims").json()["claims"] == []
    with db.connection() as conn:
        row = conn.execute("SELECT deleted_at, deleted_by FROM claims WHERE id = %s", (cid,)).fetchone()
        log = conn.execute("SELECT state, note FROM claim_review_log WHERE claim_id = %s", (cid,)).fetchall()
    assert row["deleted_at"] and str(row["deleted_by"]) == str(s["owner"]["id"])
    assert [(r["state"], r["note"]) for r in log] == [("rejected", "wrong paper")]
    again = _linked(s)
    assert again != cid  # a new claim, unreviewed; the old rejection stays on record


def test_the_checker_status_cannot_be_patched(app, fakes):
    s = setup_project(app, fakes)
    cid = _linked(s)
    url = f"/api/projects/{s['pid']}/claims/{cid}"
    refused = s["member"].patch(url, json={"status": "supported"})
    assert refused.status_code == 422, refused.text
    assert s["member"].patch(url, json={"note": "fine"}).status_code == 200
