"""Helpers for the guards that push real commits at a project full of annotations
(``test_comments_claims_and_suggestions_survive_a_git_push.py``, the sidecar round trip): one text with
a verified claim in a signed-off group, a comment thread, a suggestion and an insertion suggestion,
cloned over the real git routes (``git_stubs.real_git_server``)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from git_stubs import git, git_token, make_project, make_user

from sqa_papers import db
from sqa_papers.writing import claims, comments, groups, review, suggestions
from sqa_papers.writing.project import Who

INTRO = ("Large models memorise rare facts from their training data. They forget the rest of it.\n"
         "\n")
TEXT = ("\\section{Introduction}\n"
        + INTRO
        + "We discuss the concerns of the reviewers in this paragraph.\n"
        "\n"
        "The baseline reaches 70.2 percent accuracy on the test set.\n"
        "\n"
        "Final remarks close the paper.\n")
CLAIM = "Large models memorise rare facts from their training data."
COMMENTED = "the concerns of the reviewers"
SUGGESTED = "70.2"
INSERT_AT = "accuracy"  # an empty-range suggestion (insertion) right after this word


@dataclass
class Scene:
    project: dict
    pid: str
    work: Path
    claim: str
    thread: str
    suggestion: str
    insertion: str
    group: str
    editor: Who


def who_of(pid: str, user: dict, role: str) -> Who:
    return Who(project_id=pid, role=role, user_id=str(user["id"]))


def file_id(conn, pid: str, path: str) -> str:
    return str(conn.execute("SELECT id FROM project_files WHERE project_id = %s AND path = %s",
                            (pid, path)).fetchone()["id"])


def annotate(pid: str, author: Who) -> dict:
    at, near = TEXT.index(COMMENTED), TEXT.index(SUGGESTED)
    with db.connection() as conn:
        fid = file_id(conn, pid, "main.tex")
        claim = claims.create(conn, author, file_id=fid, start=TEXT.index(CLAIM),
                              end=TEXT.index(CLAIM) + len(CLAIM), kind="free")
        thread = comments.create_thread(conn, author, file_id=fid, body="Which concerns?", start=at,
                                        end=at + len(COMMENTED))
        sugg = suggestions.create(conn, author, file_id=fid, replacement="71.0", start=near,
                                  end=near + len(SUGGESTED))
        after = TEXT.index(INSERT_AT) + len(INSERT_AT)
        ins = suggestions.create(conn, author, file_id=fid, replacement=" overall", start=after, end=after)
        group = groups.create(conn, author, "RQ1")
        groups.assign(conn, author, [str(claim["id"])], str(group["id"]))
    return {"claim": str(claim["id"]), "thread": str(thread["id"]), "suggestion": str(sugg["id"]),
            "insertion": str(ins["id"]), "group": str(group["id"])}


def verify_and_sign(pid: str, ids: dict, reviewer: Who, signer: Who) -> None:
    with db.connection() as conn:
        seen = claims.get_claim(conn, pid, ids["claim"])["fingerprint"]
        review.set_review(conn, reviewer, ids["claim"], "verified", seen=seen)
    with db.connection() as conn:
        seen = groups.get_group(conn, pid, ids["group"])["fingerprint"]
        groups.sign_off(conn, signer, ids["group"], seen=seen)


def make_scene(base: str, tmp_path: Path, extra: dict[str, str] | None = None) -> Scene:
    owner, reviewer, signer = make_user(), make_user(), make_user()
    project = make_project(owner, {"main.tex": TEXT, "other.tex": "Another chapter.\n", **(extra or {})},
                           **{str(reviewer["id"]): "editor", str(signer["id"]): "editor"})
    pid = str(project["id"])
    ids = annotate(pid, who_of(pid, owner, "owner"))
    verify_and_sign(pid, ids, who_of(pid, reviewer, "editor"), who_of(pid, signer, "editor"))
    parts = urlsplit(base)
    url = (f"{parts.scheme}://{owner['username']}:{git_token(owner, project)}@{parts.netloc}"
           f"/git/{project['slug']}.git")
    git(tmp_path, "clone", url, "work")
    return Scene(project, pid, tmp_path / "work", editor=who_of(pid, owner, "owner"), **ids)


def push(scene: Scene, message: str = "edit") -> None:
    git(scene.work, "add", "-A")
    git(scene.work, "commit", "-qm", message)
    git(scene.work, "push", "origin", "main")


def state_of(scene: Scene) -> dict:
    """What a person sees of every annotation: passage, place, state, review and sign-off."""
    with db.connection() as conn:
        listed = claims.list_claims(conn, scene.pid)
        threads = comments.list_threads(conn, scene.pid)
        suggs = suggestions.list_suggestions(conn, scene.pid, None)
        grps = groups.list_groups(conn, scene.pid)["groups"]

    def place(a: dict) -> tuple:
        return a["path"], a["quote"], a["state"], a["start"]

    return {
        "claims": {str(c["id"]): (*place(c["anchor"]), c["review"]["status"], str(c["group_id"]))
                   for c in listed},
        "threads": {str(t["id"]): (*place(t["anchor"]), len(t["comments"])) for t in threads},
        "suggestions": {str(s["id"]): (*place(s["anchor"]), s["status"]) for s in suggs},
        "signoff": {str(g["id"]): g["signoff"]["status"] for g in grps},
    }


def accept(scene: Scene, suggestion_id: str) -> str:
    with db.connection() as conn:
        return suggestions.accept(conn, scene.editor, suggestion_id)


def expect_in_place(scene: Scene, state: dict, text: str, path: str = "main.tex",
                     claim_state: str = "ok") -> None:
    """Every annotation sits on its own passage of ``text``, once, with its review and sign-off."""
    c_path, c_quote, c_state, c_start, status, group = state["claims"][scene.claim]
    assert (c_path, c_quote, c_state, status, group) == (path, CLAIM, claim_state, "verified", scene.group)
    assert text[c_start:c_start + len(CLAIM)] == CLAIM
    t_path, t_quote, t_state, t_start, n = state["threads"][scene.thread]
    assert (t_path, t_quote, t_state, n, text.index(COMMENTED)) == (path, COMMENTED, "ok", 1, t_start)
    s = state["suggestions"][scene.suggestion]
    assert s == (path, SUGGESTED, "ok", text.index(SUGGESTED), "pending")
    i = state["suggestions"][scene.insertion]
    assert i == (path, "", "ok", text.index(INSERT_AT) + len(INSERT_AT), "pending")
    assert state["signoff"] == {scene.group: "signed"}
    assert (len(state["claims"]), len(state["threads"]), len(state["suggestions"])) == (1, 1, 2)
