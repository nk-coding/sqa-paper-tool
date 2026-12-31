"""History of a project's repository: log, per-commit diff, restore and named versions."""

from __future__ import annotations

import re
from pathlib import Path

from . import bridge, git, lock, rewrite
from . import repo as repo_mod
from .apply import is_text, write_new
from .snapshot import CLAIMS_PATH, snapshot

RS, US = "\x1e", "\x1f"
# The value of a trailer line; its name is cut in Python (``(.+?)\s*(<[^>]*>)?\s*$`` was cubic on spaces).
_TRAILER_RE = re.compile(r"^Co-authored-by:\s*+(.+)$", re.IGNORECASE | re.MULTILINE)
LOG_FORMAT = f"{RS}%H{US}%an{US}%cI{US}%s{US}%b{US}"


def _status_entries(lines: list[str]) -> list[dict]:
    files = []
    for line in lines:
        parts = line.split("\t")
        if len(parts) < 2 or not parts[0]:
            continue
        entry = {"path": parts[-1], "status": parts[0][0]}
        if entry["status"] in "RC" and len(parts) == 3:
            entry["old_path"] = parts[1]
        files.append(entry)
    return files


def _trailer_name(value: str) -> str:
    """``Name <mail>`` → ``Name``: trailing spaces and the shortest name before a final ``<…>`` (no ``>``
    inside), as the former ``(.+?)\\s*(<[^>]*>)?\\s*$`` read it."""
    value = value.rstrip()
    mail = value.find("<", max(value.rfind(">", 0, len(value) - 1) + 1, 1))
    return value[:mail].rstrip() if value.endswith(">") and mail > 0 else value


def log(repo: Path, limit: int = 50, path: str | None = None, start: str = "refs/heads/main",
        skip: int = 0) -> list[dict]:
    """``[{sha, message, authors, at, files:[{path, status}]}]`` from ``start`` back, newest first, without
    the newest ``skip``."""
    if repo_mod.main_head(repo) is None:
        return []
    args = ["log", f"--max-count={limit}", f"--skip={skip}", "-M", "--name-status",
            f"--format={LOG_FORMAT}", start]
    out = git.run(repo, *args, *(["--", path] if path else []))
    commits = []
    for chunk in out.decode("utf-8", errors="replace").split(RS)[1:]:
        sha, author, at, subject, body, rest = chunk.split(US, 5)
        authors = [author] + [_trailer_name(m.group(1)) for m in _TRAILER_RE.finditer(body)]
        commits.append({"sha": sha, "message": subject, "authors": list(dict.fromkeys(authors)), "at": at,
                        "files": _status_entries(rest.strip("\n").splitlines())})
    return commits


def replaced(repo: Path) -> list[dict]:
    """What the project was before each force push (:mod:`.rewrite`), as :func:`log` entries."""
    return [entry for sha in rewrite.backups(repo) for entry in log(repo, 1, start=sha)]


def diff(repo: Path, sha: str, path: str | None = None) -> dict:
    """Unified diff of commit ``sha`` against its first parent (root: against empty)."""
    scope = ["--", path] if path else []
    names = git.run(repo, "diff-tree", "-r", "-M", "--root", "--no-commit-id", "--name-status", sha, *scope)
    entries = _status_entries(names.decode("utf-8", errors="replace").splitlines())
    patch = git.run(repo, "diff-tree", "-r", "-M", "--root", "--no-commit-id", "-p", sha, *scope)
    chunks = re.split(r"(?m)^(?=diff --git )", patch.decode("utf-8", errors="replace"))
    chunks = [c for c in chunks if c.startswith("diff --git ")]
    files = [{**e, "diff": chunks[i] if i < len(chunks) else ""} for i, e in enumerate(entries)]
    return {"sha": sha, "files": files}


def _restore_one(conn, project_id: str, path: str, data: bytes, actor) -> bool:
    store = bridge.store()
    current = store.get_file_by_path(conn, project_id, path)
    if current is not None and current.get("generated"):
        return False
    if current is None:
        write_new(conn, project_id, path, data, actor)
    elif current.get("kind") == "text" and is_text(data):
        bridge.ydocs().replace_text(conn, str(current["id"]), data.decode("utf-8"), actor)
    elif current.get("kind") == "binary":
        store.write_binary(conn, project_id, path, data, actor)
    else:
        store.delete_file(conn, project_id, str(current["id"]))
        write_new(conn, project_id, path, data, actor)
    return True


def _live_paths(conn, project_id: str) -> dict[str, dict]:
    rows = conn.execute(
        "SELECT id, path, kind, generated FROM project_files WHERE project_id = %s AND kind <> 'folder'",
        (project_id,),
    ).fetchall()
    return {r["path"]: r for r in rows}


def restore(conn, project_id, sha: str, paths: list[str] | None, user_id: str | None) -> dict:
    """Bring files (all, or ``paths``) back to their state at ``sha`` as live edits (origin system).

    A full restore also deletes live files that did not exist at ``sha`` (generated ones stay).
    """
    pid = str(project_id)
    repo = repo_mod.ensure(pid)
    actor = bridge.make_actor("system", user_id)
    at_commit = repo_mod.list_tree(repo, sha)
    wanted = [p for p in (paths or at_commit) if p != CLAIMS_PATH]
    restored, deleted = [], []
    with conn.transaction():
        lock.xact_lock(conn, pid)
        for path in wanted:
            if path in at_commit:
                if _restore_one(conn, pid, path, repo_mod.blob(repo, at_commit[path][1]), actor):
                    restored.append(path)
            elif paths:  # explicitly asked for a path that did not exist then: delete it
                deleted += _delete_live(conn, pid, {path: _live_paths(conn, pid).get(path)})
        if not paths:
            extra = {p: r for p, r in _live_paths(conn, pid).items() if p not in at_commit}
            deleted += _delete_live(conn, pid, extra)
        bridge.reanchor(conn, pid)
    head = snapshot(conn, pid, f"Restore {', '.join(paths) if paths else 'project'} from {sha[:8]}")
    bridge.publish(conn, pid, "files", {"source": "restore", "paths": restored + deleted})
    return {"restored": restored, "deleted": deleted, "head": head}


def _delete_live(conn, project_id: str, rows: dict[str, dict | None]) -> list[str]:
    done = []
    for path, row in rows.items():
        if row is not None and not row.get("generated"):
            bridge.store().delete_file(conn, project_id, str(row["id"]))
            done.append(path)
    return done


def list_versions(conn, project_id) -> list[dict]:
    rows = conn.execute(
        "SELECT v.id, v.commit_sha, v.label, v.created_at, v.created_by, u.display_name, u.username,"
        " row_number() OVER (ORDER BY v.created_at, v.id) AS n"
        " FROM project_versions v LEFT JOIN users u ON u.id = v.created_by"
        " WHERE v.project_id = %s ORDER BY v.created_at DESC, v.id DESC",
        (str(project_id),),
    ).fetchall()
    return [_version(r) for r in rows]


def _version(r: dict) -> dict:
    by = None
    if r.get("created_by"):
        by = {"id": str(r["created_by"]), "display_name": r.get("display_name") or r.get("username")}
    return {"id": str(r["id"]), "n": r["n"], "tag": f"v/{r['n']}", "label": r["label"],
            "commit_sha": r["commit_sha"], "created_by": by, "created_at": r["created_at"]}


def create_version(conn, project_id, label: str, user_id: str | None) -> dict:
    """Snapshot now and tag main as ``v/<n>``; returns the version."""
    pid = str(project_id)
    snapshot(conn, pid, f"Version: {label}" if label else None)
    with conn.transaction():
        lock.xact_lock(conn, pid)
        repo = repo_mod.ensure(pid)
        head = repo_mod.main_head(repo)
        if head is None:
            raise LookupError("nothing to version yet")
        n = conn.execute("SELECT count(*) AS n FROM project_versions WHERE project_id = %s",
                         (pid,)).fetchone()["n"] + 1
        git.run(repo, "update-ref", f"refs/tags/v/{n}", head, git.ZERO)
        row = conn.execute(
            "INSERT INTO project_versions (project_id, commit_sha, label, created_by)"
            " VALUES (%s, %s, %s, %s) RETURNING id, commit_sha, label, created_by, created_at",
            (pid, head, label, user_id),
        ).fetchone()
    bridge.publish(conn, pid, "git", {"head": head, "version": n})
    return _version({**row, "n": n})
