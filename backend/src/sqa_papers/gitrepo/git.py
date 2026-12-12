"""Thin wrapper around the ``git`` CLI (plumbing only, never a working tree)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ZERO = "0" * 40
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
COMMITTER = ("SQA Paper Tool", "git@sqa-paper-tool.invalid")


class GitError(RuntimeError):
    """A git command failed; ``returncode`` and ``stderr`` are kept for callers."""

    def __init__(self, args: list[str], returncode: int, stderr: str):
        super().__init__(f"git {' '.join(args[:3])} failed ({returncode}): {stderr.strip()[:500]}")
        self.returncode = returncode
        self.stderr = stderr


def base_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """A clean environment: no user/system config, no prompts, fixed committer."""
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "LANG": "C.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_COMMITTER_NAME": COMMITTER[0],
        "GIT_COMMITTER_EMAIL": COMMITTER[1],
    }
    env.update(extra or {})
    return env


def run(repo: Path | None, *args: str, input: bytes | None = None, env: dict[str, str] | None = None,
        ok_codes: tuple[int, ...] = (0,)) -> bytes:
    """Run ``git --git-dir=<repo> <args>`` and return stdout; raises ``GitError`` otherwise."""
    cmd = ["git", *([f"--git-dir={repo}"] if repo else []), *args]
    proc = subprocess.run(cmd, input=input, capture_output=True, env=base_env(env), check=False)
    if proc.returncode not in ok_codes:
        raise GitError(list(args), proc.returncode, proc.stderr.decode(errors="replace"))
    return proc.stdout


def text(repo: Path | None, *args: str, **kw) -> str:
    return run(repo, *args, **kw).decode("utf-8", errors="replace").strip()


def succeeds(repo: Path | None, *args: str) -> bool:
    """Whether ``git <args>`` exits 0 (for predicates such as ``merge-base --is-ancestor``)."""
    cmd = ["git", *([f"--git-dir={repo}"] if repo else []), *args]
    return subprocess.run(cmd, capture_output=True, env=base_env(), check=False).returncode == 0
