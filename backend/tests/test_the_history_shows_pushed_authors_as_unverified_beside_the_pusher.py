"""Guard (ADR 3 §9, ``gitrepo.pushers``): a pushed commit's author and ``Co-authored-by`` trailers are
the pusher's claim. The server records the authenticated pusher of every pushed range and the history
shows those commits' authors as unverified, beside the pusher; server-made commits stay verified."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from urllib.parse import urlsplit

from db_fixtures import temp_db  # noqa: F401
from git_stubs import git, git_server, git_token, make_project, make_user  # noqa: F401

from sqa_papers import db
from sqa_papers.gitrepo import history, pushers
from sqa_papers.gitrepo import repo as repo_mod


def test_a_pushed_commit_names_its_pusher_and_marks_its_authors_unverified(git_server, tmp_path):
    base, _ = git_server
    owner = make_user()
    project = make_project(owner, {"main.tex": "one\n"})
    parts = urlsplit(base)
    secret = git_token(owner, project)
    url = f"{parts.scheme}://{owner['username']}:{secret}@{parts.netloc}/git/{project['slug']}.git"
    work = tmp_path / "work"
    git(tmp_path, "clone", url, "work")
    (work / "main.tex").write_text("one\ntwo\n")
    git(work, "add", "-A")
    git(work, "commit", "-qm", "forged\n\nCo-authored-by: Someone Else <s@example.org>")
    pushed = git(work, "rev-parse", "HEAD").stdout.strip()
    git(work, "push", "origin", "main")

    with db.connection() as conn:
        row = conn.execute("SELECT user_id, token_id, new_sha FROM git_pushes WHERE project_id = %s",
                           (project["id"],)).fetchone()
        repo = repo_mod.ensure(project["id"])
        commits = pushers.mark(history.log(repo), pushers.pushed_commits(conn, repo, project["id"]))
    assert str(row["user_id"]) == str(owner["id"]) and row["token_id"] and row["new_sha"] == pushed
    forged = next(c for c in commits if c["sha"] == pushed)
    assert "Someone Else" in forged["authors"] and forged["authors_verified"] is False
    assert forged["pushed_by"]["name"].endswith("(agent)") and forged["pushed_by"]["via"] == "token"
    assert all(c["authors_verified"] for c in commits if c["sha"] != pushed)
