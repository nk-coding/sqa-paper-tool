"""Guard: a plain push of an existing repository fills a project nobody worked in yet; replacing a history
later needs a force push by an owner. What was there, live edits included, stays under ``refs/backup``
and can be restored; editors and share links can never replace a history."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from pathlib import Path
from urllib.parse import urlsplit

import pytest
from db_fixtures import temp_db  # noqa: F401
from git_stubs import edit_live, git, git_token, make_user, real_git_server  # noqa: F401

from sqa_papers import db
from sqa_papers.gitrepo import history, rewrite
from sqa_papers.gitrepo import repo as repo_mod
from sqa_papers.gitrepo.snapshot import snapshot
from sqa_papers.projects import share, store, textdocs

PAPER = "\\documentclass{article}\n\\usepackage{fontspec}\n\\begin{document}\nHello.\n\\end{document}\n"
BIB = "@article{k1, title={A Study of Things}, author={A B}, year=2001}\n"


@pytest.fixture
def owner(temp_db):
    return make_user()


def _project(owner: dict, template: str = "article") -> dict:
    with db.connection() as conn:
        return store.create_project(conn, str(owner["id"]), "Fresh", template,
                                    textdocs.make_actor("user", user_id=str(owner["id"])))


def _url(base: str, project: dict, user: dict) -> str:
    parts = urlsplit(base)
    login = f"{user['username']}:{git_token(user, project)}"
    return f"{parts.scheme}://{login}@{parts.netloc}/git/{project['slug']}.git"


def _local(tmp_path: Path, files: dict[str, str], name: str = "local") -> Path:
    work = tmp_path / name
    work.mkdir()
    git(work, "init", "-q")
    for path, text in files.items():
        (work / path).write_text(text)
    git(work, "add", "-A")
    git(work, "commit", "-qm", "my own history")
    return work


def _paths(project: dict) -> set[str]:
    with db.connection() as conn:
        return {f["path"] for f in store.list_files(conn, str(project["id"])) if f["kind"] != "folder"}


def _text(project: dict, path: str) -> str:
    with db.connection() as conn:
        return store.read_raw(conn, store.get_file_by_path(conn, str(project["id"]), path)).decode()


def _repo(project: dict) -> Path:
    return repo_mod.path(project["id"])


def _edit(project: dict, path: str, text: str, user: dict) -> None:
    edit_live(project, path, text, user)


@pytest.mark.parametrize("template", ["article", "empty"])
@pytest.mark.parametrize("snapshotted", [True, False])
def test_a_plain_push_of_an_existing_repository_fills_an_untouched_project(
        real_git_server, owner, tmp_path, template, snapshotted):
    project = _project(owner, template)
    if snapshotted:
        with db.connection() as conn:
            snapshot(conn, project["id"])
    work = _local(tmp_path, {"paper.tex": PAPER, "sqa-refs.bib": BIB})
    git(work, "push", _url(real_git_server, project, owner), "main")
    assert _paths(project) == {"paper.tex", "sqa-refs.bib"} and _text(project, "paper.tex") == PAPER
    with db.connection() as conn:
        now = store.require_project(conn, str(project["id"]))
    assert (now["main_path"], now["engine"]) == ("paper.tex", "xelatex")
    log = [c["message"] for c in history.log(_repo(project))]
    assert log[-1] == "my own history" and "Initial snapshot" not in log
    assert rewrite.backups(_repo(project)) == []


def test_a_bibliography_of_ours_becomes_literature_in_a_project_without_one(real_git_server, owner, tmp_path):
    project = _project(owner, "empty")
    work = _local(tmp_path, {"main.tex": PAPER, "sqa-refs.bib": BIB})
    git(work, "push", _url(real_git_server, project, owner), "main")
    with db.connection() as conn:
        row = store.get_file_by_path(conn, str(project["id"]), "sqa-refs.bib")
    assert row["generated"] and "@article{k1," in _text(project, "sqa-refs.bib")


def test_a_clone_of_an_untouched_project_pushes_back_as_ever(real_git_server, owner, tmp_path):
    project = _project(owner)
    url = _url(real_git_server, project, owner)
    git(tmp_path, "clone", "-q", url, "c")
    (tmp_path / "c" / "notes.tex").write_text("n\n")
    git(tmp_path / "c", "add", "-A")
    git(tmp_path / "c", "commit", "-qm", "notes")
    git(tmp_path / "c", "push", "-q", "origin", "main")
    assert {"notes.tex", "main.tex", "sections/introduction.tex"} <= _paths(project)


def test_a_project_someone_worked_in_refuses_a_plain_push_of_other_history(real_git_server, owner, tmp_path):
    project = _project(owner)
    _edit(project, "main.tex", "mine\n", owner)
    work = _local(tmp_path, {"paper.tex": PAPER})
    assert git(work, "push", _url(real_git_server, project, owner), "main", check=False).returncode != 0
    assert _text(project, "main.tex") == "mine\n" and "paper.tex" not in _paths(project)


def test_an_owner_replaces_the_history_and_the_old_one_stays_restorable(real_git_server, owner, tmp_path):
    project = _project(owner)
    url = _url(real_git_server, project, owner)
    _edit(project, "main.tex", "first\n", owner)
    git(tmp_path, "clone", "-q", url, "c")
    _edit(project, "main.tex", "typed after the last snapshot\n", owner)
    work = _local(tmp_path, {"paper.tex": PAPER})
    git(work, "push", "--force", url, "main")
    assert _text(project, "paper.tex") == PAPER and "sections/introduction.tex" not in _paths(project)
    [kept] = rewrite.backups(_repo(project))
    assert repo_mod.file_at(_repo(project), kept, "main.tex") == b"typed after the last snapshot\n"
    assert git(work, "ls-remote", url, "refs/backup/*").stdout.split()[1] == "refs/backup/1"
    with db.connection() as conn:
        history.restore(conn, str(project["id"]), kept, ["main.tex"], str(owner["id"]))
    assert _text(project, "main.tex") == "typed after the last snapshot\n"


def test_a_server_that_fails_after_git_replaced_the_history_still_holds_the_old_one(
        real_git_server, owner, tmp_path, monkeypatch):
    project = _project(owner)
    url = _url(real_git_server, project, owner)
    _edit(project, "main.tex", "first\n", owner)
    git(tmp_path, "clone", "-q", url, "c")
    before = repo_mod.main_head(_repo(project))

    def fail(*_args):
        raise RuntimeError("disk full")

    monkeypatch.setattr(rewrite, "keep_replaced", fail)
    git(_local(tmp_path, {"paper.tex": PAPER}), "push", "--force", url, "main", check=False)
    assert repo_mod.main_head(_repo(project)) != before and rewrite.backups(_repo(project)) == [before]
    assert _text(project, "main.tex") == "first\n"


def test_editors_and_share_links_never_replace_a_history(real_git_server, owner, tmp_path):
    project, editor = _project(owner), make_user()
    _edit(project, "main.tex", "mine\n", owner)
    with db.connection() as conn:
        store.set_member(conn, str(project["id"]), str(editor["id"]), "editor")
        token = share.create_link(conn, str(project["id"]), "editor", "", None, None)["token"]
    work = _local(tmp_path, {"paper.tex": PAPER})
    for url in (_url(real_git_server, project, editor),
                f"{real_git_server}/git/s/{token}/{project['slug']}.git"):
        refused = git(work, "push", "--force", url, "main", check=False)
        assert refused.returncode != 0 and "only a project owner can force-push" in refused.stderr
        assert "refs/backup" not in git(work, "ls-remote", url).stdout
    assert _text(project, "main.tex") == "mine\n" and rewrite.backups(_repo(project)) == []


def test_a_fast_forward_by_an_owner_keeps_no_backup(real_git_server, owner, tmp_path):
    project = _project(owner)
    _edit(project, "main.tex", "mine\n", owner)
    url = _url(real_git_server, project, owner)
    git(tmp_path, "clone", "-q", url, "c")
    (tmp_path / "c" / "main.tex").write_text("theirs\n")
    git(tmp_path / "c", "commit", "-qam", "edit")
    git(tmp_path / "c", "push", "-q", "--force", "origin", "main")
    assert _text(project, "main.tex") == "theirs\n" and rewrite.backups(_repo(project)) == []
