"""Bare repository per project: ``DATA_DIR/git/<project_id>.git``.

``ensure`` creates it (branch ``main``) and (re)installs the ``pre-receive`` hook that only
accepts updates of ``refs/heads/main`` within the size caps, fast-forward unless ``MAY_REWRITE`` is set
(owners, ``smart_http``). It is safe to call
concurrently (parallel first requests, API and worker): the slow path runs under an exclusive
file lock ``DATA_DIR/git/.locks/<project_id>.lock`` (``flock``, so threads and processes on the
same data dir both wait), every step is idempotent, and the hook - written last, atomically -
marks a finished repository so the fast path needs no lock. A file lock and not the project's
advisory lock (:mod:`.lock`): callers may already hold that one on another connection.
"""

from __future__ import annotations

import fcntl
import os
import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ..config import settings
from . import git

MAY_REWRITE = "SQA_MAY_REWRITE"  # the hook's environment for a push that may replace the history
MAX_FILE_MB = 20
MAX_TOTAL_MB = 200
_SHA_RE = re.compile(r"^[0-9a-f]{4,64}$")

CONFIG = (
    ("receive.denyNonFastForwards", "true"),  # lifted per request for owners (smart_http)
    ("receive.denyDeletes", "true"),
    ("receive.fsckObjects", "true"),
    ("http.receivepack", "false"),  # enabled per request for editors (smart_http)
    ("http.uploadpack", "true"),
    ("core.quotePath", "false"),
    ("gc.auto", "0"),
)

PRE_RECEIVE = """#!/bin/sh
# Installed by sqa_papers.gitrepo.repo.ensure - rewritten on every ensure().
# receive.maxInputSize={max_input} (a changed setting rewrites this hook and the config)
zero={zero}
max_file={max_file}
max_total={max_total}
while read old new ref; do
  if [ "$ref" != refs/heads/main ]; then
    echo "only refs/heads/main can be pushed (got $ref)" >&2; exit 1
  fi
  if [ "$new" = "$zero" ]; then
    echo "main cannot be deleted" >&2; exit 1
  fi
  if [ "$old" != "$zero" ] && [ -z "${may_rewrite}" ] && ! git merge-base --is-ancestor "$old" "$new"; then
    echo "non-fast-forward push rejected: fetch and merge first (only a project owner can force-push)" >&2
    exit 1
  fi
  big=$(git rev-list --objects "$new" --not --all \\
        | git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' \\
        | awk -v m="$max_file" '$1 == "blob" && $2 > m {{ print $3; exit }}')
  if [ -n "$big" ]; then
    echo "file too large (max {max_file_mb} MB): $big" >&2; exit 1
  fi
  total=$(git ls-tree -r -l "$new" | awk '$4 != "-" {{ s += $4 }} END {{ print s + 0 }}')
  if [ "$total" -gt "$max_total" ]; then
    echo "project too large (max {max_total_mb} MB)" >&2; exit 1
  fi
done
exit 0
"""


def root() -> Path:
    return settings.data_dir / "git"


def path(project_id) -> Path:
    """Repository path; refuses anything that is not a UUID (no path tricks)."""
    return root() / f"{uuid.UUID(str(project_id))}.git"


def max_input_bytes() -> int:
    """``receive.maxInputSize``: the largest pack ``receive-pack`` accepts (``GIT_PUSH_MAX_MB``)."""
    return settings.git_push_max_mb * 1024 * 1024


def config() -> tuple[tuple[str, str], ...]:
    return (*CONFIG, ("receive.maxInputSize", str(max_input_bytes())))


def hook_script() -> str:
    return PRE_RECEIVE.format(
        zero=git.ZERO, may_rewrite=f"{{{MAY_REWRITE}}}", max_input=max_input_bytes(),
        max_file=MAX_FILE_MB * 1024 * 1024, max_total=MAX_TOTAL_MB * 1024 * 1024,
        max_file_mb=MAX_FILE_MB, max_total_mb=MAX_TOTAL_MB,
    )


def _ready(repo: Path, script: str) -> bool:
    hook = repo / "hooks" / "pre-receive"
    try:
        return (repo / "HEAD").exists() and hook.read_text() == script
    except OSError:
        return False


@contextmanager
def _init_lock(project_id) -> Iterator[None]:
    """Exclusive per-project lock around creating / configuring the repository."""
    locks = root() / ".locks"
    locks.mkdir(parents=True, exist_ok=True)
    fd = os.open(locks / f"{uuid.UUID(str(project_id))}.lock", os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)  # releases the lock


def _configure(repo: Path) -> None:
    for key, value in config():
        current = git.text(repo, "config", "--get", key, ok_codes=(0, 1))
        if current != value:
            git.run(repo, "config", key, value)


def _write_hook(repo: Path, script: str) -> None:
    hook = repo / "hooks" / "pre-receive"
    hook.parent.mkdir(exist_ok=True)
    tmp = hook.with_name(f".pre-receive.{os.getpid()}.tmp")
    tmp.write_text(script)
    tmp.chmod(0o755)
    tmp.replace(hook)


def ensure(project_id) -> Path:
    """Create the bare repository if needed and keep config + hook current; returns its path."""
    repo = path(project_id)
    script = hook_script()
    if _ready(repo, script):
        return repo
    with _init_lock(project_id):
        if _ready(repo, script):
            return repo
        if not (repo / "HEAD").exists():
            repo.parent.mkdir(parents=True, exist_ok=True)
            git.run(None, "init", "--quiet", "--bare", "--initial-branch=main", str(repo))
        _configure(repo)
        _write_hook(repo, script)
    return repo


def main_head(repo: Path) -> str | None:
    out = git.text(repo, "rev-parse", "--verify", "--quiet", "refs/heads/main", ok_codes=(0, 1))
    return out or None


def tree_of(repo: Path, commit: str | None) -> str:
    if not commit or commit == git.ZERO:
        return git.EMPTY_TREE
    return git.text(repo, "rev-parse", f"{commit}^{{tree}}")


def verify_commit(repo: Path, rev: str) -> str | None:
    """Full sha of commit ``rev`` (hex only), or None if unknown."""
    if not _SHA_RE.match(rev or ""):
        return None
    out = git.text(repo, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}", ok_codes=(0, 1, 128))
    return out or None


def blob(repo: Path, sha: str) -> bytes:
    return git.run(repo, "cat-file", "blob", sha)


def file_at(repo: Path, commit: str, file_path: str) -> bytes | None:
    """Content of ``file_path`` in ``commit`` or None if it is not a blob there."""
    spec = f"{commit}:{file_path}"
    kind = git.text(repo, "cat-file", "-t", spec, ok_codes=(0, 128))
    return git.run(repo, "cat-file", "blob", spec) if kind == "blob" else None


def list_tree(repo: Path, commit: str) -> dict[str, tuple[str, str]]:
    """``{path: (mode, blob sha)}`` of all regular files in ``commit``."""
    out = git.run(repo, "ls-tree", "-r", "-z", "--full-tree", commit)
    files: dict[str, tuple[str, str]] = {}
    for entry in out.split(b"\0"):
        if not entry:
            continue
        meta, _, name = entry.partition(b"\t")
        mode, kind, sha = meta.decode().split()
        if kind == "blob" and mode in ("100644", "100755"):
            files[name.decode("utf-8", errors="surrogateescape")] = (mode, sha)
    return files
