"""Guard: after a push the History panel is told to reload (``git`` event), also when the live files equal
the pushed commit and no merge snapshot is made (the first push of an existing repository), and every
commit of a long history can be listed page by page, each marked as pushed."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import json
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from db_fixtures import temp_db  # noqa: F401
from git_stubs import git, git_token, make_user, real_git_server  # noqa: F401

from sqa_papers import db
from sqa_papers.config import settings
from sqa_papers.gitrepo import history, pushers
from sqa_papers.gitrepo import repo as repo_mod
from sqa_papers.projects import store, textdocs
from sqa_papers.projects.events import CHANNEL

COMMITS = 60


def _existing_repository(tmp_path: Path) -> Path:
    work = tmp_path / "existing"
    work.mkdir()
    git(work, "init", "-q")
    for n in range(COMMITS):
        (work / "paper.tex").write_text(
            f"\\documentclass{{article}}\n\\begin{{document}}{n}\\end{{document}}\n")
        git(work, "add", "-A")
        git(work, "commit", "-qm", f"commit {n}")
    return work


def test_a_first_push_announces_its_history_and_all_of_it_can_be_paged(real_git_server, temp_db, tmp_path):
    owner = make_user()
    with db.connection() as conn:
        project = store.create_project(conn, str(owner["id"]), "Fresh", "empty",
                                       textdocs.make_actor("user", user_id=str(owner["id"])))
    work = _existing_repository(tmp_path)
    pushed = git(work, "rev-parse", "HEAD").stdout.strip()
    parts = urlsplit(real_git_server)
    url = (f"{parts.scheme}://{owner['username']}:{git_token(owner, project)}@{parts.netloc}"
           f"/git/{project['slug']}.git")
    with psycopg.connect(settings.database_url, autocommit=True) as listener:
        listener.execute(f"LISTEN {CHANNEL}")
        git(work, "push", url, "HEAD:main")
        events = [json.loads(n.payload) for n in listener.notifies(timeout=2)]
    repo = repo_mod.path(project["id"])
    assert repo_mod.main_head(repo) == pushed  # nothing to merge: no snapshot on top
    heads = [e["data"].get("head") for e in events
             if e["type"] == "git" and e["project_id"] == str(project["id"])]
    assert heads[-1:] == [pushed]

    pages = [history.log(repo, 25, skip=skip) for skip in (0, 25, 50, 75)]
    assert [len(p) for p in pages] == [25, 25, 10, 0]
    listed = [c for page in pages for c in page]
    assert [c["message"] for c in listed] == [f"commit {n}" for n in reversed(range(COMMITS))]
    with db.connection() as conn:
        pushers.mark(listed, pushers.pushed_commits(conn, repo, str(project["id"])))
    assert not any(c["authors_verified"] for c in listed)
