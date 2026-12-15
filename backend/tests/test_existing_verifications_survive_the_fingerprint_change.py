"""Guard (ADR 3 "Existing verifications"): migration 022 changes the fingerprint formulas (paper keys
carry the file's sha256, the claim fingerprint covers the enclosing sentence with comments, the group
fingerprint its name and description). Its data step recomputes stored review, check and sign-off
fingerprints that matched the old formula, so verified claims stay verified and signed groups stay
signed; a review that was already out of date stays ``changed``. The old formula is frozen in the
data step and pinned here by the literal of migration 013."""
# ruff: noqa: F811

import importlib

from db_fixtures import app, temp_db  # noqa: F401
from groups_support import assign, group, make_group, two_claims, verify
from verify_support import put_signoff
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import anchored

step = importlib.import_module("sqa_papers.migrations.022_verification_binds_to_what_was_seen")
OLD_KEYS = ["11111111-1111-1111-1111-111111111111#s:2", "22222222-2222-2222-2222-222222222222#fig:3"]


def test_the_frozen_old_formula_is_the_one_of_migration_013():
    assert step.old_fingerprint("Prior work~reported  it \\cite{k2}. % note", OLD_KEYS) == \
        "b13bc434c0b8bb3d28da959107a69deb"


def _as_before_022(conn, pid: str, gid: str) -> None:
    """Store what a database before 022 held: fingerprints of the old formulas."""
    rows = conn.execute("SELECT * FROM claims WHERE project_id = %s", (pid,)).fetchall()
    anchors = anchored.as_json(conn, pid, [str(r["anchor_id"]) for r in rows])
    keys = step._old_keys(conn, [str(r["id"]) for r in rows])
    lines = []
    for r in rows:
        old = step.old_fingerprint(anchors[str(r["anchor_id"])]["quote"], keys[str(r["id"])])
        conn.execute("UPDATE claims SET review_fingerprint = %s, check_fingerprint = %s WHERE id = %s",
                     (old, old, r["id"]))
        if str(r["group_id"]) == gid:
            lines.append((str(r["id"]), old, "verified"))
    conn.execute("UPDATE validation_groups SET signoff_fingerprint = %s WHERE id = %s",
                 (step.old_group_fingerprint(lines), gid))


def _statuses(s) -> dict[str, str]:
    listed = s["member"].get(f"/api/projects/{s['pid']}/claims").json()
    return {c["id"]: c["review"]["status"] for c in listed}


def test_verified_claims_and_signed_groups_survive_and_stale_reviews_stay_changed(app, fakes):
    s = two_claims(app, fakes)
    gid = make_group(s, "RQ1")
    assign(s, gid, s["a"])
    verify(s, s["a"], s["b"])
    assert put_signoff(s["member"], s["groups"], gid).status_code == 200
    with db.connection() as conn:
        _as_before_022(conn, s["pid"], gid)
        conn.execute("UPDATE claims SET review_fingerprint = 'stale' WHERE id = %s", (s["b"],))
    assert _statuses(s) == {s["a"]: "changed", s["b"]: "changed"}  # what 022 without a data step shows
    assert group(s, gid)["signoff"]["status"] == "changed"

    with db.connection() as conn:
        step.run(conn)
    assert _statuses(s) == {s["a"]: "verified", s["b"]: "changed"}
    assert group(s, gid)["signoff"]["status"] == "signed"
    with db.connection() as conn:
        due = conn.execute("SELECT id FROM claims WHERE project_id = %s "
                           "AND check_fingerprint IS DISTINCT FROM review_fingerprint",
                           (s["pid"],)).fetchall()
    assert [str(r["id"]) for r in due] == [s["b"]]  # a's check is current again, no re-check needed
