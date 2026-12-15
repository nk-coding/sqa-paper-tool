"""Guard (ADR 3 §5, docs/develop/claim-verification.md#four-eyes): the project's review rule decides who
may verify a claim and sign off a group, from server-side attribution (the claim's author and last
editors), never from names.

- ``relaxed``: anyone with the role; self-verification and self-sign-off are recorded and the report
  marks them and states the rule.
- ``non_author_signoff``: anyone verifies (own claims marked self-verified); a sign-off needs someone
  who neither verified nor last edited any member claim.
- ``strict``: nobody verifies a claim they wrote or last edited, also by rewriting its sentence in the
  editor; nobody signs off a group in which they verified or last edited a claim.

New projects start ``non_author_signoff``; only the owner, in person, changes the rule."""
# ruff: noqa: F811

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from groups_support import OTHER, assign, link, make_group
from verify_support import SENTENCE, setup_project
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db


def _setup(app, fakes, rule: str) -> dict:
    """The owner's token wrote claims ``a`` and ``b``; ``rev`` and ``third`` are editors."""
    s = setup_project(app, fakes, review_rule=rule)
    s["a"] = link(s, SENTENCE, f"{s['paper']['ref']}#s:2")
    s["b"] = link(s, OTHER, f"{s['paper']['ref']}#s:3")
    s["groups"] = f"/api/projects/{s['pid']}/validation-groups"
    for name in ("rev", "third"):
        client, user = signed_in(app)
        with db.connection() as conn:
            conn.execute("INSERT INTO project_members (project_id, user_id, role) VALUES (%s, %s, 'editor')",
                         (s["pid"], user["id"]))
        s[name], s[name + "_user"] = client, user
    s["gid"] = make_group(s, "RQ1")
    assign(s, s["gid"], s["a"], s["b"])
    return s


def _review(s, client, cid: str):
    return client.put(f"/api/projects/{s['pid']}/claims/{cid}/review", json={"state": "verified"})


def _sign(s, client):
    return client.put(f"{s['groups']}/{s['gid']}/signoff", json={"note": "checked"})


def test_strict_refuses_verifying_ones_own_claim_and_signing_what_one_verified(app, fakes):
    s = _setup(app, fakes, "strict")
    own = _review(s, s["member"], s["a"])
    assert own.status_code == 403 and own.json()["code"] == "review_rule", own.text
    for cid in (s["a"], s["b"]):
        done = _review(s, s["rev"], cid)
        assert done.status_code == 200 and done.json()["review"]["self"] is False, done.text
    assert _sign(s, s["rev"]).status_code == 403  # verified a member claim
    assert _sign(s, s["member"]).status_code == 403  # wrote them (through the token)
    signed = _sign(s, s["third"])
    assert signed.status_code == 200, signed.text
    assert signed.json()["signoff"]["self"] is False and signed.json()["signoff"]["rule"] == "strict"


def test_non_author_signoff_marks_self_verification_and_needs_an_independent_signer(app, fakes):
    s = _setup(app, fakes, "non_author_signoff")
    own = _review(s, s["member"], s["a"])
    assert own.status_code == 200 and own.json()["review"]["self"] is True, own.text
    assert _review(s, s["rev"], s["b"]).json()["review"]["self"] is False
    assert _sign(s, s["member"]).status_code == 403
    assert _sign(s, s["rev"]).status_code == 403
    assert _sign(s, s["third"]).status_code == 200


def test_relaxed_allows_everything_and_the_report_marks_it(app, fakes):
    s = _setup(app, fakes, "relaxed")
    for cid in (s["a"], s["b"]):
        assert _review(s, s["member"], cid).json()["review"]["self"] is True
    signed = _sign(s, s["member"])
    assert signed.status_code == 200 and signed.json()["signoff"]["self"] is True, signed.text
    report = s["member"].get(f"{s['groups']}/report", params={"format": "md"})
    assert report.status_code == 200, report.text
    text = report.text
    assert "Review rule: relaxed" in text and "(self-verified)" in text and "self-sign-off" in text


def test_rewriting_a_claims_sentence_makes_one_its_last_editor_even_after_compaction(app, fakes):
    if not fakes.real:
        pytest.skip("needs the real documents (update log)")
    from sqa_papers.projects import textdocs
    from sqa_papers.ydocs import service, store

    s = _setup(app, fakes, "strict")
    with db.connection() as conn:
        text = service.read_text(conn, s["fid"])
        service.replace_text(conn, s["fid"], text.replace("prior work reported", "prior work showed"),
                             textdocs.make_actor("user", user_id=str(s["rev_user"]["id"])))
        assert store.compact(conn, s["fid"])  # the update log goes; who wrote to the file stays
        assert not conn.execute("SELECT 1 FROM ydoc_updates WHERE file_id = %s AND user_id = %s",
                                (s["fid"], s["rev_user"]["id"])).fetchone()
    refused = _review(s, s["rev"], s["a"])
    assert refused.status_code == 403 and refused.json()["code"] == "review_rule", refused.text
    assert _review(s, s["third"], s["a"]).status_code == 200
    assert _review(s, s["rev"], s["b"]).status_code == 200  # the other sentence is untouched


def test_new_projects_start_non_author_signoff_and_only_the_owner_changes_the_rule(app):
    owner, _ = signed_in(app)
    made = owner.post("/api/projects", json={"title": "Four eyes", "template": "article"})
    assert made.status_code == 201 and made.json()["review_rule"] == "non_author_signoff", made.text
    pid = made.json()["id"]
    editor, user = signed_in(app)
    with db.connection() as conn:
        conn.execute("INSERT INTO project_members (project_id, user_id, role) VALUES (%s, %s, 'editor')",
                     (pid, user["id"]))
    token, _ = agent_client(app, owner, scopes=("projects:read", "projects:write"), project_id=pid)
    url = f"/api/projects/{pid}/review-rule"
    assert editor.put(url, json={"review_rule": "relaxed"}).status_code in (403, 404)
    assert token.put(url, json={"review_rule": "relaxed"}).status_code in (401, 403, 404)
    assert owner.put(url, json={"review_rule": "bogus"}).status_code == 422
    done = owner.put(url, json={"review_rule": "strict"})
    assert done.status_code == 200 and done.json()["review_rule"] == "strict", done.text
