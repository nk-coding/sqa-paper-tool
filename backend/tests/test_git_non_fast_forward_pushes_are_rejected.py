"""Guard: the repository accepts only fast-forward updates of ``main`` within the size caps from everyone
but an owner who force-pushes (``test_git_an_untouched_project_takes_any_history_and_only_owners_
replace_one.py``); other refs, deleting main and oversized files are refused and change nothing."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from urllib.parse import urlsplit

from db_fixtures import temp_db  # noqa: F401
from git_stubs import git, git_server, git_token, live_text, make_project, make_user  # noqa: F401

from sqa_papers.gitrepo import repo as repo_mod


def _setup(base: str, tmp_path, files: dict[str, str], role: str = "owner"):
    owner = make_user()
    member = owner if role == "owner" else make_user()
    project = make_project(owner, files, **({} if role == "owner" else {str(member["id"]): role}))
    parts = urlsplit(base)
    secret = git_token(member, project)
    url = f"{parts.scheme}://{member['username']}:{secret}@{parts.netloc}/git/{project['slug']}.git"
    git(tmp_path, "clone", url, "a")
    git(tmp_path, "clone", url, "b")
    return project, tmp_path / "a", tmp_path / "b"


def _commit(work, name: str, text: str, message: str) -> None:
    (work / name).write_text(text)
    git(work, "add", name)
    git(work, "commit", "-qm", message)


def test_git_non_fast_forward_pushes_are_rejected(git_server, tmp_path):
    base, _ = git_server
    project, a, b = _setup(base, tmp_path, {"main.tex": "start\n"}, role="editor")
    _commit(a, "main.tex", "from a\n", "a")
    git(a, "push", "origin", "main")
    _commit(b, "main.tex", "from b\n", "b")

    plain = git(b, "push", "origin", "main", check=False)
    forced = git(b, "push", "--force", "origin", "main", check=False)
    assert plain.returncode != 0 and forced.returncode != 0
    assert live_text(project, "main.tex") == "from a\n"
    head = repo_mod.main_head(repo_mod.path(project["id"]))
    assert head == git(a, "rev-parse", "HEAD").stdout.strip()


def test_only_main_can_be_pushed_and_it_cannot_be_deleted(git_server, tmp_path):
    base, _ = git_server
    project, a, _ = _setup(base, tmp_path, {"main.tex": "start\n"})
    _commit(a, "other.tex", "x\n", "side")
    assert git(a, "push", "origin", "HEAD:refs/heads/feature", check=False).returncode != 0
    assert git(a, "push", "origin", "HEAD:refs/tags/t1", check=False).returncode != 0
    assert git(a, "push", "origin", ":main", check=False).returncode != 0
    assert live_text(project, "other.tex") is None
    refs = git(a, "ls-remote", "origin").stdout
    assert "feature" not in refs and "t1" not in refs and "refs/heads/main" in refs


def test_files_over_the_size_cap_are_rejected(git_server, tmp_path, monkeypatch):
    base, _ = git_server
    monkeypatch.setattr(repo_mod, "MAX_FILE_MB", 1)
    project, a, _ = _setup(base, tmp_path, {"main.tex": "start\n"})
    (a / "big.bin").write_bytes(b"\xff" * (1024 * 1024 + 10))
    git(a, "add", "big.bin")
    git(a, "commit", "-qm", "big")
    proc = git(a, "push", "origin", "main", check=False)
    assert proc.returncode != 0
    assert "too large" in proc.stderr
    assert live_text(project, "big.bin") is None
