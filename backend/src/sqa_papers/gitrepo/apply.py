"""Apply a pushed range ``old..new`` to the live project.

Per changed path (``git diff-tree -M --raw``):

- text file → three-way merge of (old version, pushed version, live text) with
  ``git merge-file``; the result goes through ``ydocs.service.replace_text`` (origin ``git``)
  as a minimal diff, so anchors and concurrent edits survive. **Conflict policy:** hunks
  both sides changed differently take the pushed side (``merge-file --theirs``); the paths
  are reported and a ``git`` project event with ``warning: "conflicts"`` is published.
- new file → ``projects.store.create_text_file`` / ``write_binary``; deleted → ``delete_file``;
  renamed → ``rename`` (+ merge when the content changed as well).
- generated files (``project_files.generated``) and symlinks/submodules are ignored.
- ``.sqa/claims.json`` → ``writing.sidecar.import_claims`` (with the old version as ``base``: only
  anchor entries the pusher changed re-anchor a claim).

Afterwards annotations are re-anchored and a snapshot on top of ``new`` makes main == live.
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import bridge, git
from . import repo as repo_mod
from .snapshot import CLAIMS_PATH, snapshot

log = logging.getLogger(__name__)

REGULAR = ("100644", "100755")


@dataclass(frozen=True)
class Change:
    status: str          # A, M, D, T or R (score dropped)
    path: str
    old_path: str | None
    old_sha: str
    new_sha: str
    new_mode: str


@dataclass
class Outcome:
    applied: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"applied": self.applied, "ignored": self.ignored, "conflicts": self.conflicts}


def changes(repo: Path, old: str, new: str) -> list[Change]:
    """Changed regular paths between two commits, renames detected."""
    out = git.run(repo, "diff-tree", "-r", "-M", "--raw", "-z",
                  repo_mod.tree_of(repo, old), repo_mod.tree_of(repo, new))
    tokens = [t.decode("utf-8", errors="surrogateescape") for t in out.split(b"\0")]
    result, i = [], 0
    while i < len(tokens) and tokens[i].startswith(":"):
        _old_mode, new_mode, old_sha, new_sha, status = tokens[i][1:].split()
        if status[0] in "RC":
            result.append(Change("R", tokens[i + 2], tokens[i + 1], old_sha, new_sha, new_mode))
            i += 3
        else:
            result.append(Change(status[0], tokens[i + 1], None, old_sha, new_sha, new_mode))
            i += 2
    return result


def is_text(data: bytes) -> bool:
    if b"\0" in data[:8192]:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def merge_text(base: str, live: str, pushed: str) -> tuple[str, int]:
    """Three-way merge; returns (text, number of conflicting hunks resolved to ``pushed``)."""
    if live == base or pushed == live:
        return pushed, 0
    if pushed == base:
        return live, 0
    with tempfile.TemporaryDirectory(prefix="sqa-merge-") as tmp:
        names = []
        for name, content in (("live", live), ("base", base), ("pushed", pushed)):
            (Path(tmp) / name).write_text(content, encoding="utf-8", newline="")
            names.append(str(Path(tmp) / name))
        cmd = ["git", "merge-file", "-p", "-L", "live", "-L", "base", "-L", "pushed", *names]
        first = subprocess.run(cmd, capture_output=True, env=git.base_env(), check=False)
        if first.returncode >= 128:
            raise git.GitError(cmd[1:], first.returncode, first.stderr.decode(errors="replace"))
        if first.returncode == 0:
            return first.stdout.decode("utf-8"), 0
        theirs = subprocess.run([*cmd[:2], "--theirs", *cmd[2:]], capture_output=True,
                                env=git.base_env(), check=False)
        return theirs.stdout.decode("utf-8"), first.returncode


def as_text(path: str, data: bytes) -> str | None:
    """Text for a new file: the project store's rule (text file name + UTF-8) when it has one."""
    rule = getattr(bridge.store(), "as_text", None)
    if rule is not None:
        return rule(path, data)
    return data.decode("utf-8") if is_text(data) else None


def write_new(conn, project_id: str, path: str, data: bytes, actor) -> None:
    store = bridge.store()
    text = as_text(path, data)
    if text is not None:
        store.create_text_file(conn, project_id, path, text, actor)
    else:
        store.write_binary(conn, project_id, path, data, actor)


def _update(conn, repo: Path, project_id: str, ch: Change, current: dict, actor, out: Outcome) -> None:
    pushed = repo_mod.blob(repo, ch.new_sha)
    file_id = str(current["id"])
    if current.get("kind") == "text" and is_text(pushed):
        base = repo_mod.blob(repo, ch.old_sha) if ch.old_sha != git.ZERO else b""
        live = bridge.ydocs().read_text(conn, file_id)
        text, conflicts = merge_text(base.decode("utf-8", errors="replace"), live, pushed.decode("utf-8"))
        if conflicts:
            out.conflicts.append(ch.path)
        bridge.ydocs().replace_text(conn, file_id, text, actor)
    elif current.get("kind") == "binary":
        bridge.store().write_binary(conn, project_id, ch.path, pushed, actor)
    else:  # a text file became binary: replace the file
        bridge.store().delete_file(conn, project_id, file_id)
        write_new(conn, project_id, ch.path, pushed, actor)


def _follow_rename(conn, project_id: str, ch: Change, current: dict | None) -> dict | None:
    store = bridge.store()
    source = store.get_file_by_path(conn, project_id, ch.old_path)
    if source is None or source.get("generated"):
        return current
    if current is None:
        store.rename(conn, project_id, str(source["id"]), ch.path)
        return store.get_file_by_path(conn, project_id, ch.path)
    store.delete_file(conn, project_id, str(source["id"]))
    return current


def apply_change(conn, repo: Path, project_id: str, ch: Change, actor, out: Outcome) -> None:
    """Apply one change in a savepoint; a change the store refuses is reported as ignored."""
    try:
        with conn.transaction():
            _apply_change(conn, repo, project_id, ch, actor, out)
    except (ValueError, *_store_errors()) as exc:
        log.warning("push to project %s: %s not applied: %s", project_id, ch.path, exc)
        out.ignored.append(ch.path)


def _store_errors() -> tuple[type[Exception], ...]:
    errors = bridge.optional("sqa_papers.projects.errors")
    base = getattr(errors, "ProjectError", None) if errors else None
    return (base,) if base else ()


def _apply_change(conn, repo: Path, project_id: str, ch: Change, actor, out: Outcome) -> None:
    store = bridge.store()
    if ch.status == "D":
        current = store.get_file_by_path(conn, project_id, ch.path)
        if current is not None and not current.get("generated"):
            store.delete_file(conn, project_id, str(current["id"]))
            out.applied.append(ch.path)
        return
    current = store.get_file_by_path(conn, project_id, ch.path)
    if ch.new_mode not in REGULAR or (current or {}).get("generated"):
        out.ignored.append(ch.path)
        return
    if ch.status == "R":
        current = _follow_rename(conn, project_id, ch, current)
    if current is None:
        write_new(conn, project_id, ch.path, repo_mod.blob(repo, ch.new_sha), actor)
    else:
        _update(conn, repo, project_id, ch, current, actor, out)
    out.applied.append(ch.path)


def apply_push(conn, project_id, old: str, new: str, user_id: str | None = None) -> dict:
    """Merge ``old..new`` into the live documents, re-anchor, then snapshot on top of ``new``."""
    pid = str(project_id)
    repo = repo_mod.ensure(pid)
    actor = bridge.make_actor("git", user_id)
    out = Outcome()
    claims: bytes | None = None
    base: bytes | None = None
    with conn.transaction():
        for ch in changes(repo, old, new):
            if ch.path == CLAIMS_PATH:
                claims = None if ch.status == "D" else repo_mod.blob(repo, ch.new_sha)
                base = None if ch.old_sha == git.ZERO else repo_mod.blob(repo, ch.old_sha)
                continue
            apply_change(conn, repo, pid, ch, actor, out)
        if claims is not None and bridge.import_claims(conn, pid, claims, user_id, base):
            out.applied.append(CLAIMS_PATH)
        bridge.settle(conn, pid, user_id)
        bridge.reanchor(conn, pid)
    sha = snapshot(conn, pid, f"Merge live edits into push {new[:8]}", after_push=new)
    result = {**out.as_dict(), "head": sha or new}
    bridge.publish(conn, pid, "files", {"source": "git", "paths": out.applied})
    if not sha:  # no merge snapshot announced the new head: the history changed all the same
        bridge.publish(conn, pid, "git", {"head": new})
    if out.conflicts:
        log.warning("push %s to project %s: conflicting hunks took the pushed side in %s",
                    new[:12], pid, ", ".join(out.conflicts))
        bridge.publish(conn, pid, "git",
                       {"warning": "conflicts", "paths": out.conflicts, "head": result["head"]})
    return result
