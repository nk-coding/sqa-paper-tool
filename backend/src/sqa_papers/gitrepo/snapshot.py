"""Commit the live state of a project to ``refs/heads/main`` (git plumbing, no working tree).

The tree is built from ``projects.materialize.files`` (all text + binary files, generated
ones included) plus ``.sqa/claims.json`` from ``writing.sidecar.export_claims``. Clones leave the
platform, so the tree is the external view: ``sqa-refs.bib`` without the confidential papers that
have no confirmed public identifier (``writing.refs.external_files``, ``left_out``) and the sidecar
without any confidential paper's evidence. A commit is
made only when that tree differs from main's tree. Authors are the users whose live edits
since the last snapshot are included (first editor = author, the rest ``Co-authored-by``);
the committer is always "SQA Paper Tool".
"""

from __future__ import annotations

import logging
from pathlib import Path

from . import bridge, git, lock, tree
from . import repo as repo_mod

log = logging.getLogger(__name__)

CLAIMS_PATH = ".sqa/claims.json"
EMAIL_DOMAIN = "users.sqa-paper-tool.invalid"


def collect(conn, project_id) -> dict[str, bytes]:
    """``{path: bytes}`` of the live project as it should appear in git (the external view)."""
    materialize = bridge.required("sqa_papers.projects.materialize")
    live = materialize.files(conn, str(project_id))
    refs = bridge.optional("sqa_papers.writing.refs")
    if refs is not None:
        live = refs.external_files(conn, str(project_id), live)
    files: dict[str, bytes] = {}
    for f in live:
        data = f.get("data")
        if f.get("kind") == "folder" or data is None:
            continue
        files[f["path"]] = data.encode() if isinstance(data, str) else bytes(data)
    claims = bridge.export_claims(conn, project_id)
    if claims is not None:
        files[CLAIMS_PATH] = claims
    return files


def authors(conn, project_id, since: int, upto: int) -> list[tuple[str, str]]:
    """(name, email) of users with live edits in ``(since, upto]``, in order of first edit."""
    rows = conn.execute(
        "SELECT u.username, u.display_name, min(y.id) AS first FROM ydoc_updates y"
        " JOIN project_files f ON f.id = y.file_id JOIN users u ON u.id = y.user_id"
        " WHERE f.project_id = %s AND y.id > %s AND y.id <= %s AND y.origin <> 'git'"
        " GROUP BY u.id, u.username, u.display_name ORDER BY first",
        (str(project_id), since, upto),
    ).fetchall()
    return [(r["display_name"] or r["username"], f"{r['username']}@{EMAIL_DOMAIN}") for r in rows]


def default_message(repo: Path, parent: str | None, new_tree: str) -> str:
    if parent is None:
        return "Initial snapshot"
    paths = tree.changed_paths(repo, repo_mod.tree_of(repo, parent), new_tree)
    if len(paths) == 1:
        return f"Update {paths[0]}"
    if len(paths) <= 3:
        return "Update " + ", ".join(paths)
    return f"Update {len(paths)} files"


def commit(repo: Path, new_tree: str, parent: str | None, message: str,
           people: list[tuple[str, str]]) -> str:
    """``commit-tree`` + ``update-ref`` with old-value check; returns the new sha."""
    author = people[0] if people else git.COMMITTER
    trailers = "".join(f"Co-authored-by: {name} <{email}>\n" for name, email in people[1:])
    body = message.rstrip() + "\n" + (f"\n{trailers}" if trailers else "")
    env = {"GIT_AUTHOR_NAME": author[0], "GIT_AUTHOR_EMAIL": author[1]}
    args = ["commit-tree", new_tree, *(["-p", parent] if parent else [])]
    sha = git.text(repo, *args, input=body.encode(), env=env)
    git.run(repo, "update-ref", "-m", "sqa snapshot", "refs/heads/main", sha, parent or git.ZERO)
    return sha


def push_pending(conn, project_id) -> bool:
    row = conn.execute(
        "SELECT 1 FROM jobs WHERE kind = 'git_apply_push' AND status IN ('queued', 'running')"
        " AND payload->>'project_id' = %s LIMIT 1",
        (str(project_id),),
    ).fetchone()
    return row is not None


def _parent(conn, project_id, head: str | None, recorded: str | None, after_push: str | None) -> bool:
    """Whether main (``head``) may be used as parent of the next snapshot."""
    expected = after_push or recorded
    if head == expected or recorded is None and after_push is None:
        return True
    if after_push is not None or push_pending(conn, project_id):
        log.info("snapshot of %s waits: main %s is not applied yet", project_id, (head or "-")[:12])
        return False
    log.warning("project %s: main %s differs from git_head %s; continuing on main",
                project_id, (head or "-")[:12], (recorded or "-")[:12])
    return True


def snapshot(conn, project_id, message: str | None = None, *, after_push: str | None = None,
             allow_empty: bool = False) -> str | None:
    """Commit the live state if it differs from main; returns the new commit sha or None.

    ``after_push`` (used by push handling) is the pushed commit main must point at. ``allow_empty``
    commits even an unchanged tree, so ``message`` lands in the history (a flip of the confidential
    flag, ``projects.confidentiality``).
    """
    pid = str(project_id)
    with conn.transaction():
        lock.xact_lock(conn, pid)
        row = conn.execute("SELECT git_head, git_synced_upto FROM projects WHERE id = %s", (pid,)).fetchone()
        if row is None:
            raise LookupError(f"project {pid} not found")
        repo = repo_mod.ensure(pid)
        head = repo_mod.main_head(repo)
        if not _parent(conn, pid, head, row["git_head"], after_push):
            return None
        upto = bridge.ydocs().max_update_id(conn, pid)
        new_tree = tree.build(repo, collect(conn, pid))
        sha = None
        if head is None or allow_empty and message or new_tree != repo_mod.tree_of(repo, head):
            people = authors(conn, pid, row["git_synced_upto"], upto)
            sha = commit(repo, new_tree, head, message or default_message(repo, head, new_tree), people)
        _record(conn, pid, sha or head, upto)
    if sha:
        bridge.publish(conn, pid, "git", {"head": sha})
    return sha


def _record(conn, project_id: str, head: str | None, upto: int) -> None:
    conn.execute(
        "UPDATE projects SET git_head = %s, git_synced_upto = greatest(git_synced_upto, %s),"
        " dirty_at = CASE WHEN EXISTS (SELECT 1 FROM ydoc_updates y JOIN project_files f"
        "   ON f.id = y.file_id WHERE f.project_id = %s AND y.id > %s) THEN dirty_at ELSE NULL END"
        " WHERE id = %s",
        (head, upto, project_id, upto, project_id),
    )
