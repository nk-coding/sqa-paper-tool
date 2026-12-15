"""Guard (docs/develop/git-bridge.md, "What survives a push"): a ``.sqa/claims.json`` pushed back keeps
every claim's id, review, group and sign-off and does not duplicate it. A claim's anchor follows the
sidecar only when the pusher changed that claim's anchor entry; an entry the pusher left as it was
(stale against a moved passage, a renamed file or a re-attach made live since the clone) never pulls a
claim off its passage."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import json

from annotated_push_support import INTRO, TEXT, expect_in_place, file_id, make_scene, push, state_of
from db_fixtures import temp_db  # noqa: F401
from git_stubs import git, live_text, real_git_server  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import claims, review

SIDECAR = ".sqa/claims.json"
PARAGRAPH = INTRO.rstrip("\n")  # both sentences of the claim's paragraph


def _edit_sidecar(sc, **fields) -> dict:
    path = sc.work / SIDECAR
    doc = json.loads(path.read_text())
    [item] = doc["claims"]
    assert item["id"] == sc.claim and item["group"] == "RQ1"
    for key, value in fields.items():
        if key == "anchor":
            item["anchor"].update(value)
        else:
            item[key] = value
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    return item


def _claim(sc) -> dict:
    with db.connection() as conn:
        [claim] = claims.list_claims(conn, sc.pid)
    return claim


def test_a_pushed_sidecar_keeps_claim_ids_reviews_groups_and_sign_offs(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    _edit_sidecar(sc, note="Checked against the appendix.")
    pushed = TEXT.replace(INTRO, "Opening from git.\n\n" + INTRO)
    (sc.work / "main.tex").write_text(pushed)
    push(sc)

    expect_in_place(sc, state_of(sc), pushed)
    assert _claim(sc)["note"] == "Checked against the appendix."
    git(sc.work, "pull", "--ff-only")
    [item] = json.loads((sc.work / SIDECAR).read_text())["claims"]
    assert (item["id"], item["group"], item["note"]) == (sc.claim, "RQ1", "Checked against the appendix.")


def test_a_stale_sidecar_entry_does_not_pull_a_moved_claim_off_its_passage(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    _edit_sidecar(sc, note="Moved with its file.")
    git(sc.work, "mv", "main.tex", "intro.tex")
    pushed = TEXT.replace(INTRO, "") + "\n" + INTRO.rstrip("\n") + "\n"
    (sc.work / "intro.tex").write_text(pushed)
    push(sc)

    assert live_text(sc.project, "intro.tex") == pushed
    expect_in_place(sc, state_of(sc), pushed, path="intro.tex", claim_state="fuzzy")


def _reattach_live_and_verify(sc) -> None:
    """A person widens the claim to its whole paragraph after the clone and verifies it again."""
    start = TEXT.index(PARAGRAPH)
    with db.connection() as conn:
        fid = file_id(conn, sc.pid, "main.tex")
        claims.reattach(conn, sc.editor, sc.claim, file_id=fid, start=start, end=start + len(PARAGRAPH))
    with db.connection() as conn:
        reviewer = conn.execute("SELECT reviewed_by FROM claims WHERE id = %s", (sc.claim,)).fetchone()
        who = sc.editor.__class__(project_id=sc.pid, role="editor", user_id=str(reviewer["reviewed_by"]))
        review.set_review(conn, who, sc.claim, "verified", seen=claims.get_claim(conn, sc.pid,
                                                                                 sc.claim)["fingerprint"])


def test_a_live_reattach_survives_a_push_of_an_older_sidecar(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    _reattach_live_and_verify(sc)
    with db.connection() as conn:
        anchor_before = conn.execute("SELECT anchor_id FROM claims WHERE id = %s", (sc.claim,)).fetchone()
    _edit_sidecar(sc, note="Only the note changed in git.")
    push(sc)

    claim = _claim(sc)
    assert claim["note"] == "Only the note changed in git."
    assert (claim["anchor"]["quote"], claim["review"]["status"]) == (PARAGRAPH, "verified")
    with db.connection() as conn:
        anchor_after = conn.execute("SELECT anchor_id FROM claims WHERE id = %s", (sc.claim,)).fetchone()
    assert anchor_after == anchor_before


def test_a_sidecar_anchor_the_pusher_changed_moves_the_claim(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    _edit_sidecar(sc, anchor={"quote": "They forget the rest of it.", "prefix": "", "suffix": ""})
    push(sc)

    claim = _claim(sc)
    assert str(claim["id"]) == sc.claim
    assert (claim["anchor"]["quote"], claim["anchor"]["state"]) == ("They forget the rest of it.", "ok")
    assert claim["review"]["status"] == "changed"  # verified on other words: worth a new look
