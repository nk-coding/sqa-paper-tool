"""Guard: a group's sign-off holds for exactly the group and members it covered (ADR 2 §5, §7; ADR 3 §6).

A person with the editor role signs a group off only when it has claims and every member is verified
(else 409 naming the blocking claims). The sign-off names the group fingerprint the person saw and
stores it; a renamed or re-described group, a member's new evidence or rewritten sentence, a member
joining or leaving, or a re-review shows the sign-off as ``changed`` until it is signed again. Every
sign-off and revoke is logged; progress counts are exact."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from groups_support import OTHER, assign, group, link, make_group, two_claims, verify
from verify_support import SENTENCE, put_signoff
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import groups

REWRITTEN = SENTENCE.replace("prior work reported", "prior work claimed")


def test_the_group_fingerprint_covers_name_description_ids_claim_fingerprints_and_statuses():
    def claim(cid, fp, status):
        return {"id": cid, "fingerprint": fp, "review": {"status": status}}

    row = {"name": "RQ1", "description": "Does it hold?"}
    a, b = claim("a", "f1", "verified"), claim("b", "f2", "verified")
    base = groups.fingerprint(row, [a, b])
    assert base == groups.fingerprint(row, [b, a])
    assert base != groups.fingerprint(row, [a])
    assert base != groups.fingerprint(row, [a, claim("b", "f3", "verified")])
    assert base != groups.fingerprint(row, [a, claim("b", "f2", "changed")])
    assert base != groups.fingerprint({**row, "name": "RQ2"}, [a, b])
    assert base != groups.fingerprint({**row, "description": "It does not hold."}, [a, b])


def test_sign_off_needs_every_member_verified_and_names_the_blocking_claims(app, fakes):
    s = two_claims(app, fakes)
    gid = make_group(s, "RQ1")
    url = f"{s['groups']}/{gid}/signoff"
    empty = s["member"].put(url, json={})
    assert empty.status_code == 409 and empty.json()["blocking"] == []

    assign(s, gid, s["a"], s["b"])
    verify(s, s["a"])
    blocked = s["member"].put(url, json={"note": "done"})
    assert blocked.status_code == 409, blocked.text
    assert [b["claim"] for b in blocked.json()["blocking"]] == [s["b"]]
    assert blocked.json()["blocking"][0]["status"] == "unverified"

    verify(s, s["b"])
    progress = group(s, gid)["progress"]
    assert (progress["total"], progress["verified"], progress["unverified"]) == (2, 2, 0)
    assert s["member"].put(url, json={"note": "RQ1 holds"}).status_code == 422  # no fingerprint named
    signed = put_signoff(s["member"], s["groups"], gid, "RQ1 holds")
    assert signed.status_code == 200, signed.text
    out = signed.json()["signoff"]
    assert out["status"] == "signed" and out["note"] == "RQ1 holds" and out["at"]
    assert out["by"]["id"] == str(s["owner"]["id"])


def test_a_member_change_turns_the_sign_off_changed_until_signed_again(app, fakes):
    s = two_claims(app, fakes)
    gid = make_group(s, "RQ1")
    assign(s, gid, s["a"])
    verify(s, s["a"])
    url = f"{s['groups']}/{gid}/signoff"
    assert put_signoff(s["member"], s["groups"], gid).status_code == 200
    assert group(s, gid)["signoff"]["status"] == "signed"

    link(s, OTHER, f"{s['paper']['ref']}#s:5")  # another claim's evidence: not a member
    assert group(s, gid)["signoff"]["status"] == "signed"
    text = fakes.docs.texts[s["fid"]]
    fakes.docs.texts[s["fid"]] = text.replace("prior work reported", "prior work claimed")
    assert group(s, gid)["signoff"]["status"] == "changed"  # the member's sentence was rewritten
    verify(s, s["a"])
    assert group(s, gid)["signoff"]["status"] == "changed"  # re-verified, but not signed again
    assert put_signoff(s["member"], s["groups"], gid).status_code == 200
    assert group(s, gid)["signoff"]["status"] == "signed"

    verify(s, s["b"])
    assign(s, gid, s["b"])  # a new member, even a verified one
    assert group(s, gid)["signoff"]["status"] == "changed"
    assign(s, None, s["b"])
    assert group(s, gid)["signoff"]["status"] == "signed"

    link(s, REWRITTEN, f"{s['paper']['ref']}#s:6")
    assert group(s, gid)["signoff"]["status"] == "changed"  # new evidence on a member

    revoked = s["member"].delete(url)
    assert revoked.status_code == 200 and revoked.json()["signoff"]["status"] == "none"
    log = s["member"].get(f"{s['groups']}/{gid}/log").json()
    assert [entry["state"] for entry in log] == ["revoked", "signed", "signed"]
    assert log[1]["members"][0]["claim"] == s["a"] and log[1]["fingerprint"]


def test_deleting_a_group_leaves_its_claims_ungrouped(app, fakes):
    s = two_claims(app, fakes)
    gid = make_group(s, "RQ1")
    assign(s, gid, s["a"], s["b"])
    listed = s["member"].get(s["groups"]).json()
    assert listed["ungrouped"]["total"] == 0
    assert s["member"].delete(f"{s['groups']}/{gid}").status_code == 204
    listed = s["member"].get(s["groups"]).json()
    assert listed["groups"] == [] and listed["ungrouped"]["total"] == 2
    claims = s["member"].get(f"/api/projects/{s['pid']}/claims").json()
    assert {c["group_id"] for c in claims} == {None}


def test_a_renamed_or_re_described_group_shows_its_sign_off_changed(app, fakes):
    s = two_claims(app, fakes)
    gid = make_group(s, "RQ1")
    assign(s, gid, s["a"])
    verify(s, s["a"])
    assert put_signoff(s["member"], s["groups"], gid).status_code == 200
    assert s["member"].patch(f"{s['groups']}/{gid}", json={"name": "RQ1 (all of it)"}).status_code == 200
    assert group(s, gid)["signoff"]["status"] == "changed"
    assert put_signoff(s["member"], s["groups"], gid).status_code == 200
    edited = s["member"].patch(f"{s['groups']}/{gid}", json={"description": "Signed off. Trust me."})
    assert edited.status_code == 200
    assert group(s, gid)["signoff"]["status"] == "changed"


def test_a_sign_off_of_a_group_that_moved_on_since_it_was_seen_is_refused(app, fakes):
    s = two_claims(app, fakes)
    gid = make_group(s, "RQ1")
    assign(s, gid, s["a"])
    verify(s, s["a"])
    seen = group(s, gid)["fingerprint"]
    edited = s["member"].patch(f"{s['groups']}/{gid}", json={"description": "Changed meanwhile"})
    assert edited.status_code == 200
    late = s["member"].put(f"{s['groups']}/{gid}/signoff", json={"fingerprint": seen})
    assert late.status_code == 409 and late.json()["code"] == "moved", late.text
    assert group(s, gid)["signoff"]["status"] == "none"


def test_a_deleted_group_keeps_its_sign_off_log_and_frees_its_name(app, fakes):
    s = two_claims(app, fakes)
    gid = make_group(s, "RQ1")
    assign(s, gid, s["a"])
    verify(s, s["a"])
    assert put_signoff(s["member"], s["groups"], gid).status_code == 200
    assert s["member"].delete(f"{s['groups']}/{gid}").status_code == 204
    assert s["member"].get(f"{s['groups']}/{gid}/log").status_code == 404
    with db.connection() as conn:
        log = conn.execute("SELECT state FROM validation_group_log WHERE group_id = %s", (gid,)).fetchall()
        row = conn.execute("SELECT deleted_at, deleted_by FROM validation_groups WHERE id = %s",
                           (gid,)).fetchone()
    assert [r["state"] for r in log] == ["signed"] and row["deleted_at"] and row["deleted_by"]
    assert make_group(s, "RQ1") != gid
