"""Guard: a push is merged three-way into the live documents (base = what the pusher cloned),
so live edits made meanwhile survive; afterwards main equals the live state.
Conflicting hunks take the pushed side and raise a ``git`` warning event."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from urllib.parse import urlsplit

import git_stubs
from db_fixtures import temp_db  # noqa: F401
from git_stubs import edit_live, git, git_server, git_token, live_text, make_project, make_user  # noqa: F401

from sqa_papers import db

LINES = "".join(f"line {i}\n" for i in range(1, 21))


def _clone(base: str, project: dict, user: dict, dest) -> None:
    parts = urlsplit(base)
    secret = git_token(user, project)
    url = f"{parts.scheme}://{user['username']}:{secret}@{parts.netloc}/git/{project['slug']}.git"
    git(dest.parent, "clone", url, dest.name)


def test_a_push_merges_with_concurrent_live_edits(git_server, tmp_path):
    base, _ = git_server
    owner, coauthor = make_user(), make_user()
    project = make_project(owner, {"main.tex": LINES, "old.tex": "to be removed\n", "a.tex": "rename me\n"},
                           **{str(coauthor["id"]): "editor"})
    work = tmp_path / "work"
    _clone(base, project, owner, work)

    edit_live(project, "main.tex", LINES.replace("line 2\n", "line 2 edited live\n"), coauthor)
    (work / "main.tex").write_text(LINES.replace("line 18\n", "line 18 edited in git\n"))
    (work / "new.tex").write_text("brand new\n")
    (work / "fig.png").write_bytes(b"\x89PNG\r\n\x1a\n\0\0binary")
    git(work, "rm", "-q", "old.tex")
    git(work, "mv", "a.tex", "b.tex")
    git(work, "add", "-A")
    git(work, "commit", "-qm", "local work")
    git(work, "push", "origin", "main")

    merged = live_text(project, "main.tex")
    assert "line 2 edited live\n" in merged and "line 18 edited in git\n" in merged
    assert live_text(project, "new.tex") == "brand new\n"
    assert live_text(project, "b.tex") == "rename me\n"
    assert live_text(project, "old.tex") is None and live_text(project, "a.tex") is None
    with db.connection() as conn:
        png = conn.execute("SELECT kind FROM project_files WHERE project_id = %s AND path = 'fig.png'",
                           (project["id"],)).fetchone()
        head = conn.execute("SELECT git_head FROM projects WHERE id = %s", (project["id"],)).fetchone()
        origins = {r["origin"] for r in conn.execute(
            "SELECT y.origin FROM ydoc_updates y JOIN project_files f ON f.id = y.file_id"
            " WHERE f.project_id = %s", (project["id"],))}
    assert png["kind"] == "binary"
    assert "git" in origins
    assert git_stubs.REAL or str(project["id"]) in git_stubs.REANCHORED

    git(work, "pull", "--ff-only")
    assert git(work, "rev-parse", "HEAD").stdout.strip() == head["git_head"]
    assert (work / "main.tex").read_text() == merged
    assert coauthor["username"] in git(work, "log", "-1", "--format=%an").stdout


def test_conflicting_hunks_take_the_pushed_side_and_warn(git_server, tmp_path):
    base, _ = git_server
    owner = make_user()
    project = make_project(owner, {"main.tex": LINES})
    work = tmp_path / "work"
    _clone(base, project, owner, work)

    edit_live(project, "main.tex", LINES.replace("line 5\n", "line 5 LIVE\n"), owner)
    (work / "main.tex").write_text(LINES.replace("line 5\n", "line 5 PUSHED\n"))
    git(work, "commit", "-qam", "conflict")
    git(work, "push", "origin", "main")

    text = live_text(project, "main.tex")
    assert "line 5 PUSHED\n" in text and "LIVE" not in text and "<<<<<<<" not in text
    warnings = [e for e in git_stubs.EVENTS
                if e[0] == str(project["id"]) and e[2].get("warning") == "conflicts"]
    assert git_stubs.REAL or warnings and warnings[-1][2]["paths"] == ["main.tex"]


def test_pushes_to_generated_files_are_ignored_and_reverted_in_main(git_server, tmp_path):
    base, _ = git_server
    owner = make_user()
    project = make_project(owner, {"main.tex": "x\n"})
    with db.connection() as conn:
        git_stubs.add_text(conn, project["id"], "sqa-refs.bib", "@misc{a}\n", git_stubs.actor("system"),
                           generated="sqa-refs")
    work = tmp_path / "work"
    _clone(base, project, owner, work)
    (work / "sqa-refs.bib").write_text("@misc{hacked}\n")
    git(work, "commit", "-qam", "edit generated")
    git(work, "push", "origin", "main")

    assert live_text(project, "sqa-refs.bib") == "@misc{a}\n"
    git(work, "pull", "--ff-only")
    assert (work / "sqa-refs.bib").read_text() == "@misc{a}\n"
