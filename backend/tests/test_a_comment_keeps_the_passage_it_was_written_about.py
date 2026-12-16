"""Guard (docs/develop/anchors.md, "What an anchor was first placed on"): a comment thread or claim keeps the
text it was first written about. The anchor's quote follows edits; ``original_quote`` and ``original_path``
never change, not even on re-attach, and the git snapshot of that moment shows the passage in place: a new
thread or claim on unsnapshotted text has git snapshot it now, not after the idle delay."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import pytest
from annotated_push_support import file_id, who_of
from db_fixtures import temp_db  # noqa: F401
from git_stubs import edit_live, make_project, make_user, real_git_server  # noqa: F401

from sqa_papers import db
from sqa_papers import jobs as job_queue
from sqa_papers.access.common import AccessError
from sqa_papers.gitrepo import snapshot
from sqa_papers.writing import anchor_origin, claims, comments

FIRST = "\n".join(f"Line {n}." for n in range(1, 13)) + "\nLarge models memorise rare facts.\nThe end.\n"
QUOTE = "Large models memorise rare facts"
EDITED = FIRST.replace("rare facts", "very rare facts").replace("Line 1.\n", "")


def _thread(pid: str, who) -> dict:
    with db.connection() as conn:
        return comments.create_thread(conn, who, file_id=file_id(conn, pid, "main.tex"), body="Which facts?",
                                      start=FIRST.index(QUOTE), end=FIRST.index(QUOTE) + len(QUOTE))


def test_an_edited_passage_keeps_its_original_quote_and_its_snapshot(real_git_server):
    owner = make_user()
    project = make_project(owner, {"main.tex": FIRST})
    pid, who = str(project["id"]), who_of(str(project["id"]), owner, "owner")
    thread = _thread(pid, who)
    with db.connection() as conn:
        first_sha = snapshot.snapshot(conn, pid)
    edit_live(project, "main.tex", EDITED, owner)
    with db.connection() as conn:
        assert snapshot.snapshot(conn, pid) not in (None, first_sha)
        anchor = comments.get_thread(conn, pid, thread["id"])["anchor"]
        origin = anchor_origin.find(conn, pid, anchor["id"])
        whole = anchor_origin.find(conn, pid, anchor["id"], context=None)
    assert anchor["quote"] == "Large models memorise very rare facts"
    assert (anchor["original_quote"], anchor["original_path"]) == (QUOTE, "main.tex")
    assert anchor["created_at"]
    assert origin["sha"] == first_sha and origin["passage"] == QUOTE and origin["passage_line"] == 13
    assert origin["first_line"] == 5 and origin["before"].startswith("Line 5.\n")
    assert origin["after"] == ".\nThe end.\n"
    assert whole["first_line"] == 1 and whole["before"] + whole["passage"] + whole["after"] == FIRST


def test_reattaching_moves_the_anchor_but_not_its_origin(real_git_server):
    owner = make_user()
    project = make_project(owner, {"main.tex": FIRST})
    pid, who = str(project["id"]), who_of(str(project["id"]), owner, "owner")
    with db.connection() as conn:
        fid = file_id(conn, pid, "main.tex")
        claim = claims.create(conn, who, file_id=fid, start=FIRST.index(QUOTE),
                              end=FIRST.index(QUOTE) + len(QUOTE), kind="free")
        at = FIRST.index("The end")
        claims.reattach(conn, who, str(claim["id"]), file_id=fid, start=at, end=at + len("The end"))
        anchor = claims.get_claim(conn, pid, str(claim["id"]))["anchor"]
    assert anchor["quote"] == "The end" and anchor["original_quote"] == QUOTE


def test_an_anchor_of_another_project_or_never_snapshotted_has_no_origin(real_git_server):
    owner = make_user()
    project, other = make_project(owner, {"main.tex": FIRST}), make_project(owner, {"main.tex": "x\n"})
    pid = str(project["id"])
    thread = _thread(pid, who_of(pid, owner, "owner"))
    with db.connection() as conn:
        aid = comments.get_thread(conn, pid, thread["id"])["anchor"]["id"]
        with pytest.raises(AccessError) as never:
            anchor_origin.find(conn, pid, aid)
        with pytest.raises(AccessError) as foreign:
            anchor_origin.find(conn, str(other["id"]), aid)
    assert never.value.code == "not_in_history" and foreign.value.code == "not_found"


def _snapshot_jobs(conn, pid: str) -> list[dict]:
    return conn.execute("SELECT status, run_after <= now() AS due FROM jobs WHERE kind = 'git_snapshot' "
                        "AND payload->>'project_id' = %s", (pid,)).fetchall()


def test_a_new_thread_on_unsnapshotted_text_has_it_snapshotted_now(real_git_server):
    owner = make_user()
    project = make_project(owner, {"main.tex": FIRST})
    pid = str(project["id"])
    with db.connection() as conn:
        conn.execute("UPDATE projects SET dirty_at = now() WHERE id = %s", (pid,))
        job_queue.enqueue("git_snapshot", {"project_id": pid}, conn=conn,
                          run_after=conn.execute("SELECT now() + interval '2 minutes' AS t").fetchone()["t"])
    _thread(pid, who_of(pid, owner, "owner"))
    with db.connection() as conn:
        assert [dict(j) for j in _snapshot_jobs(conn, pid)] == [{"status": "queued", "due": True}]
        conn.execute("DELETE FROM jobs WHERE payload->>'project_id' = %s", (pid,))
    _thread(pid, who_of(pid, owner, "owner"))
    with db.connection() as conn:
        assert [dict(j) for j in _snapshot_jobs(conn, pid)] == [{"status": "queued", "due": True}]
        snapshot.snapshot(conn, pid)
        conn.execute("DELETE FROM jobs WHERE payload->>'project_id' = %s", (pid,))
    _thread(pid, who_of(pid, owner, "owner"))
    with db.connection() as conn:
        assert _snapshot_jobs(conn, pid) == []
