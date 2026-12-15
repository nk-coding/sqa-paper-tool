"""Guard (docs/develop/git-bridge.md, "What survives a push"): everything anchored in the text — comment
threads, claims with their review, group and sign-off, suggestions — stays on its passage through a real
``git push`` that changes the files: text inserted before it, the passage moved, the file renamed, a push
that touches another file only, a live edit in flight. An edited passage is followed (a verified claim
shows ``changed``, a suggestion on it turns stale on accept); a deleted passage leaves a visible orphan,
never a silently deleted or duplicated annotation."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from annotated_push_support import (
    CLAIM,
    COMMENTED,
    INTRO,
    SUGGESTED,
    TEXT,
    accept,
    expect_in_place,
    file_id,
    make_scene,
    push,
    state_of,
)
from db_fixtures import temp_db  # noqa: F401
from git_stubs import edit_live, git, live_text, real_git_server  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import claims
from sqa_papers.ydocs import Actor
from sqa_papers.ydocs import store as ystore
from sqa_papers.ydocs.text import apply_edits, capture, load_doc


def test_text_inserted_before_the_passages_keeps_every_annotation_on_its_passage(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    pushed = TEXT.replace("\\section{Introduction}\n",
                          "\\section{Introduction}\nA new opening paragraph written in git.\n\n")
    (sc.work / "main.tex").write_text(pushed)
    push(sc)

    assert live_text(sc.project, "main.tex") == pushed
    expect_in_place(sc, state_of(sc), pushed)
    assert accept(sc, sc.suggestion) == "accepted"
    assert accept(sc, sc.insertion) == "accepted"
    assert "reaches 71.0 percent accuracy overall on" in live_text(sc.project, "main.tex")


def test_a_passage_moved_within_the_file_takes_its_claim_along(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    pushed = TEXT.replace(INTRO, "") + "\n" + INTRO.rstrip("\n") + "\n"
    (sc.work / "main.tex").write_text(pushed)
    push(sc)

    assert live_text(sc.project, "main.tex") == pushed
    # The passage was deleted and re-inserted (a push is a text diff): found again by its quote, it is
    # marked fuzzy ("worth a look"), but it is the same claim with its review and sign-off.
    expect_in_place(sc, state_of(sc), pushed, claim_state="fuzzy")


def test_a_renamed_file_keeps_its_annotations(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    (sc.work / "chapters").mkdir()
    git(sc.work, "mv", "main.tex", "chapters/intro.tex")
    pushed = TEXT.replace("Final remarks", "Some final remarks")
    (sc.work / "chapters" / "intro.tex").write_text(pushed)
    push(sc, "move the introduction")

    assert live_text(sc.project, "main.tex") is None
    assert live_text(sc.project, "chapters/intro.tex") == pushed
    expect_in_place(sc, state_of(sc), pushed, path="chapters/intro.tex")


def test_a_file_rewritten_beyond_rename_detection_moves_its_annotations_visibly(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    git(sc.work, "mv", "main.tex", "intro.tex")
    rewritten = "".join(f"Line {i} of a rewritten chapter.\n" for i in range(40))
    pushed = rewritten + TEXT
    (sc.work / "intro.tex").write_text(pushed)
    push(sc, "rewrite and rename")

    assert live_text(sc.project, "main.tex") is None
    state = state_of(sc)
    # git saw a delete and an add: the annotations are found again in the new file by their quotes,
    # marked fuzzy, with review and sign-off unchanged (none is lost, none duplicated).
    c_path, c_quote, c_state, _, status, _ = state["claims"][sc.claim]
    assert (c_path, c_quote, c_state, status) == ("intro.tex", CLAIM, "fuzzy", "verified")
    assert state["threads"][sc.thread][:3] == ("intro.tex", COMMENTED, "fuzzy")
    assert state["suggestions"][sc.suggestion][:3] == ("intro.tex", SUGGESTED, "fuzzy")
    assert state["signoff"] == {sc.group: "signed"}
    assert (len(state["claims"]), len(state["threads"]), len(state["suggestions"])) == (1, 1, 2)


def test_an_edited_passage_is_followed_and_shows_as_changed(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    pushed = (TEXT.replace("rare facts", "rare and obscure facts")
              .replace("the concerns of the reviewers", "the concerns of all reviewers")
              .replace("70.2", "70.4"))
    (sc.work / "main.tex").write_text(pushed)
    push(sc)

    state = state_of(sc)
    claim = state["claims"][sc.claim]
    edited = CLAIM.replace("rare facts", "rare and obscure facts")
    assert (claim[1], claim[2], claim[4]) == (edited, "ok", "changed")
    assert state["signoff"] == {sc.group: "changed"}
    assert state["threads"][sc.thread][1:3] == ("the concerns of all reviewers", "ok")
    assert accept(sc, sc.suggestion) == "stale"
    assert "70.4" in live_text(sc.project, "main.tex")
    assert accept(sc, sc.insertion) == "accepted"


def test_a_deleted_passage_leaves_visible_orphans(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    pushed = (TEXT.replace(INTRO, "")
              .replace("We discuss the concerns of the reviewers in this paragraph.\n\n", "")
              .replace("The baseline reaches 70.2 percent accuracy on the test set.\n\n", ""))
    (sc.work / "main.tex").write_text(pushed)
    push(sc)

    state = state_of(sc)
    claim = state["claims"][sc.claim]
    assert (claim[2], claim[4], claim[5]) == ("orphaned", "orphaned", sc.group)
    assert state["threads"][sc.thread][2:] == ("orphaned", None, 1)
    assert state["suggestions"][sc.suggestion][2] == "orphaned"
    assert state["signoff"] == {sc.group: "changed"}
    assert accept(sc, sc.suggestion) == "stale"
    with db.connection() as conn:
        listed = claims.list_claims(conn, sc.pid)
    assert listed[0]["review"]["state"] == "verified"  # kept: re-attached to the same text it holds again


def test_a_deleted_file_leaves_visible_orphans(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    git(sc.work, "rm", "-q", "main.tex")
    push(sc, "drop the introduction")

    state = state_of(sc)
    assert state["claims"][sc.claim][2] == "orphaned" and state["claims"][sc.claim][4] == "orphaned"
    assert state["threads"][sc.thread][2] == "orphaned"
    assert {s[2] for s in state["suggestions"].values()} == {"orphaned"}


def _anchor_rows(pid: str) -> list[dict]:
    with db.connection() as conn:
        return conn.execute("SELECT * FROM anchors WHERE project_id = %s ORDER BY id", (pid,)).fetchall()


def test_a_push_to_another_file_leaves_every_annotation_untouched(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    before, rows = state_of(sc), _anchor_rows(sc.pid)
    (sc.work / "other.tex").write_text("Another chapter, rewritten in git.\n")
    push(sc)

    assert live_text(sc.project, "other.tex") == "Another chapter, rewritten in git.\n"
    assert _anchor_rows(sc.pid) == rows
    assert state_of(sc) == before
    expect_in_place(sc, before, TEXT)


def test_live_edits_before_and_during_a_push_keep_every_annotation(real_git_server, tmp_path):
    sc = make_scene(real_git_server, tmp_path)
    edit_live(sc.project, "main.tex", TEXT.replace("Final remarks", "Short final remarks"),
              {"id": sc.editor.user_id})
    with db.connection() as conn:
        fid = file_id(conn, sc.pid, "main.tex")
        browser, btext = load_doc(ystore.load_state(conn, fid))  # a browser that has not seen the push
    pushed = TEXT.replace("\\section{Introduction}\n", "\\section{Introduction}\nOpening from git.\n\n")
    (sc.work / "main.tex").write_text(pushed)
    push(sc)
    at = str(btext).index("We discuss")
    update = capture(browser, lambda: apply_edits(btext, [(at, at, "In short, ")]))
    with db.connection() as conn:
        ystore.append(conn, fid, update, Actor("user", sc.editor.user_id))

    text = live_text(sc.project, "main.tex")
    assert text == pushed.replace("Final remarks", "Short final remarks").replace("We discuss",
                                                                                  "In short, We discuss")
    expect_in_place(sc, state_of(sc), text)
