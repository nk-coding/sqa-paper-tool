"""Guard: parallel first accesses to a project's repository (several requests, API and worker) all
get a complete bare repository - no "could not lock config file" from concurrent init/config."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import get_context
from pathlib import Path

from sqa_papers.gitrepo import git
from sqa_papers.gitrepo import repo as repo_mod


def _ensure_in_process(data_dir: str, project_id: str) -> str:
    """Runs in a spawned process; returns the error text instead of raising (GitError does not pickle)."""
    repo_mod.root = lambda: Path(data_dir) / "git"
    try:
        return str(repo_mod.ensure(project_id))
    except Exception as exc:  # noqa: BLE001
        return f"error: {exc}"


def _assert_complete(repo) -> None:
    assert git.text(repo, "symbolic-ref", "HEAD") == "refs/heads/main"
    for key, value in repo_mod.CONFIG:
        assert git.text(repo, "config", "--get", key) == value
    hook = repo / "hooks" / "pre-receive"
    assert hook.read_text() == repo_mod.hook_script()
    assert hook.stat().st_mode & 0o111


def test_parallel_ensure_calls_in_threads_all_succeed(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_mod, "root", lambda: tmp_path / "git")
    project_id = str(uuid.uuid4())
    with ThreadPoolExecutor(max_workers=12) as pool:
        paths = list(pool.map(lambda _: repo_mod.ensure(project_id), range(24)))
    assert set(paths) == {repo_mod.path(project_id)}
    _assert_complete(paths[0])


def test_parallel_ensure_calls_in_processes_all_succeed(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_mod, "root", lambda: tmp_path / "git")
    project_id = str(uuid.uuid4())
    with get_context("spawn").Pool(6) as pool:
        paths = pool.starmap_async(_ensure_in_process, [(str(tmp_path), project_id)] * 12).get(timeout=60)
    assert set(paths) == {str(repo_mod.path(project_id))}
    _assert_complete(repo_mod.path(project_id))


def test_ensure_repairs_missing_config_and_an_outdated_hook(tmp_path, monkeypatch):
    monkeypatch.setattr(repo_mod, "root", lambda: tmp_path / "git")
    repo = repo_mod.ensure(uuid.uuid4())
    git.run(repo, "config", "--unset", "gc.auto")
    (repo / "hooks" / "pre-receive").write_text("#!/bin/sh\nexit 0\n")
    assert repo_mod.ensure(repo.name.removesuffix(".git")) == repo
    _assert_complete(repo)
