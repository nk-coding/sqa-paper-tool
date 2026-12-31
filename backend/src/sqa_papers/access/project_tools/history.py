"""History of the token's project (the git snapshots, which are the external view: no confidential
references): commits, diffs, files at a commit, restore, named versions."""

from __future__ import annotations

from ..common import AccessError, Viewer
from .common import Result, project, result, tool

MAX_DIFF_CHARS = 60_000
MAX_FILE_LINES = 400


def _repo(project_id: str):
    from ...gitrepo import repo as repo_mod

    return repo_mod.ensure(project_id)


def _commit(project_id: str, sha: str) -> tuple:
    from ...gitrepo import repo as repo_mod

    repo = _repo(project_id)
    full = repo_mod.verify_commit(repo, str(sha or "").strip())
    if full is None:
        raise AccessError(f"No commit {sha!r} in the project's history.", "not_found", 404)
    return repo, full


@tool("list_history", "projects:read",
      "Commits of the project's history, newest first (sha, message, authors, time, changed files); "
      "`path` limits to one file, `skip` leaves out the newest (for the next page). "
      "`replaced` (owners): the state before each force push; its sha works "
      "like any other.")
def list_history(conn, viewer: Viewer, limit: int = 20, path: str | None = None,
                 skip: int = 0) -> Result:
    from ...gitrepo import history

    _row, who = project(conn, viewer)
    repo = _repo(who.project_id)
    commits = history.log(repo, max(1, min(int(limit), 200)), path or None,
                          skip=max(0, min(int(skip), 1_000_000)))
    return result(who, {"commits": commits,
                        **({"replaced": history.replaced(repo)} if who.role == "owner" else {})})


@tool("get_history_diff", "projects:read",
      "Unified diff of one commit against its parent (optionally one path).")
def get_history_diff(conn, viewer: Viewer, sha: str, path: str | None = None) -> Result:
    from ...gitrepo import history

    _row, who = project(conn, viewer)
    repo, full = _commit(who.project_id, sha)
    out, used = history.diff(repo, full, path or None), 0
    for f in out["files"]:
        room = max(0, MAX_DIFF_CHARS - used)
        f["truncated"] = len(f["diff"]) > room
        f["diff"] = f["diff"][:room]
        used += len(f["diff"])
    return result(who, out)


@tool("read_file_at_version", "projects:read",
      "A text file as it was at commit `sha` (lines start_line..end_line, at most 400 per call).")
def read_file_at_version(conn, viewer: Viewer, sha: str, path: str, start_line: int = 1,
                         end_line: int | None = None) -> Result:
    from ...gitrepo import history
    from ...gitrepo import repo as repo_mod

    _row, who = project(conn, viewer)
    repo, full = _commit(who.project_id, sha)
    data = repo_mod.file_at(repo, full, str(path or "").strip().lstrip("/"))
    if data is None:
        raise AccessError(f"No file {path!r} at {full[:8]}.", "not_found", 404)
    if not history.is_text(data):
        return result(who, {"sha": full, "path": path, "binary": True, "size": len(data)})
    lines = data.decode("utf-8", errors="replace").split("\n")
    first = max(1, int(start_line or 1))
    last = min(len(lines), int(end_line or len(lines)), first + MAX_FILE_LINES - 1)
    return result(who, {"sha": full, "path": path, "start_line": first, "end_line": last,
                        "total_lines": len(lines), "text": "\n".join(lines[first - 1:last])})


@tool("restore_version", "projects:write",
      "Bring files back to their state at commit `sha` as live edits: `paths` = only these, else the "
      "whole project (files that did not exist then are deleted). The restore itself is a new commit.")
def restore_version(conn, viewer: Viewer, sha: str, paths: list[str] | None = None) -> Result:
    from ...gitrepo import history

    _row, who = project(conn, viewer, "editor")
    _repo_, full = _commit(who.project_id, sha)
    restored = history.restore(conn, who.project_id, full, list(paths) if paths else None, who.user_id)
    return result(who, restored)


@tool("list_versions", "projects:read", "Named versions (tags v/<n>) with label, commit and author.")
def list_versions(conn, viewer: Viewer) -> Result:
    from ...gitrepo import history

    _row, who = project(conn, viewer)
    return result(who, {"versions": history.list_versions(conn, who.project_id)})


@tool("create_version", "projects:write", "Snapshot the project now and name it as a version (`label`).")
def create_version(conn, viewer: Viewer, label: str = "") -> Result:
    from ...gitrepo import history

    _row, who = project(conn, viewer, "editor")
    try:
        version = history.create_version(conn, who.project_id, str(label or "").strip()[:200], who.user_id)
    except LookupError as exc:
        raise AccessError(str(exc), "empty", 409) from exc
    return result(who, {"version": version})
