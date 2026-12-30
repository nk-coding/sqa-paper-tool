"""Resource demands of every project for admins (``GET /api/admin/projects/usage``).

Privacy: a project is shown only by the first ``TITLE_PREFIX`` characters of its title followed by
"…" (always, so the length is not revealed) and its owner. Nothing else about it leaves this module:
no id, slug, full title, files, members or papers (guard
``test_the_admin_usage_overview_shows_only_a_title_prefix_and_the_owner.py``).

Figures, each from one grouped query over all projects (no per-project round trips):

* storage: entries and binary bytes of the file tree, exactly what the project quota counts
  (``projects.store.usage_by_project``), plus the PDF versions of the project's own paper rows
  (``paper_files.size``; logical bytes: identical PDFs are one blob on disk);
* disk, for the server as a whole: what is really used, since a sum over the projects counts a file
  that several of them hold (a project copy) once each. Bytes of the blob store on disk (every file
  once; also source versions and build outputs, which no project figure has), cached like git, and
  the size of the database;
* git: bytes of the bare repository on disk, measured like the git quota
  (``gitrepo.incoming.disk_usage``), per project from the filesystem, cached ``GIT_CACHE_SECONDS``;
* AI: prompt and completion tokens per model from ``llm_usage``, last ``WINDOW_DAYS`` days and all time;
* compile: builds in the window and build time (window and all time) from ``project_builds``;
* agent traffic: token calls and characters served in the window from ``audit_log`` (rows of one
  call share its transaction time, so a call is a distinct ``(token_id, at)``).
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

from . import blobs
from .config import settings
from .gitrepo import repo as git_repo
from .gitrepo.incoming import disk_usage
from .projects import store

TITLE_PREFIX = 3
WINDOW_DAYS = 30
GIT_CACHE_SECONDS = 300  # also how long the blob store's size is kept
_WINDOW = f"now() - interval '{WINDOW_DAYS} days'"

_size_cache: dict[Path, tuple[float, int]] = {}
_size_lock = threading.Lock()


def title_prefix(title: str | None) -> str:
    """The first ``TITLE_PREFIX`` characters and "…", whatever the length."""
    return (title or "").strip()[:TITLE_PREFIX] + "…"


def _folder_bytes(folder: Path) -> int:
    """Size of a folder on disk, measured at most every ``GIT_CACHE_SECONDS``."""
    now = time.monotonic()
    with _size_lock:
        hit = _size_cache.get(folder)
    if hit and now - hit[0] < GIT_CACHE_SECONDS:
        return hit[1]
    size = disk_usage(folder)
    with _size_lock:
        _size_cache[folder] = (now, size)
    return size


def git_bytes(project_id: str) -> int:
    """Size of the project's bare repository."""
    return _folder_bytes(git_repo.path(project_id))


def _disk(conn) -> dict:
    """What the server really uses: stored files (each once) and the database."""
    database = conn.execute("SELECT pg_database_size(current_database()) AS bytes").fetchone()["bytes"]
    return {"blob_bytes": _folder_bytes(blobs.blob_dir()), "database_bytes": database}


def _papers(conn) -> dict[str, dict]:
    rows = conn.execute(
        "SELECT p.project_id, count(*) AS files, coalesce(sum(f.size), 0)::bigint AS bytes"
        " FROM paper_files f JOIN papers p ON p.id = f.paper_id WHERE p.project_id IS NOT NULL"
        " GROUP BY p.project_id").fetchall()
    return {str(r["project_id"]): {"files": r["files"], "bytes": r["bytes"]} for r in rows}


def _tokens(conn) -> dict[str | None, list[dict]]:
    rows = conn.execute(
        "SELECT project_id, model,"
        f" coalesce(sum(prompt_tokens) FILTER (WHERE at > {_WINDOW}), 0)::bigint AS prompt_30d,"
        f" coalesce(sum(completion_tokens) FILTER (WHERE at > {_WINDOW}), 0)::bigint AS completion_30d,"
        " sum(prompt_tokens)::bigint AS prompt, sum(completion_tokens)::bigint AS completion"
        " FROM llm_usage GROUP BY project_id, model ORDER BY model").fetchall()
    out: dict[str | None, list[dict]] = {}
    for r in rows:
        key = str(r["project_id"]) if r["project_id"] else None
        out.setdefault(key, []).append({k: r[k] for k in ("model", "prompt_30d", "completion_30d",
                                                          "prompt", "completion")})
    return out


def _builds(conn) -> dict[str, dict]:
    rows = conn.execute(
        f"SELECT project_id, count(*) FILTER (WHERE started_at > {_WINDOW}) AS count_30d,"
        f" coalesce(sum(duration_ms) FILTER (WHERE started_at > {_WINDOW}), 0)::bigint AS ms_30d,"
        " coalesce(sum(duration_ms), 0)::bigint AS ms_total"
        " FROM project_builds GROUP BY project_id").fetchall()
    return {str(r["project_id"]): {k: r[k] for k in ("count_30d", "ms_30d", "ms_total")} for r in rows}


def _agents(conn) -> dict[str, dict]:
    rows = conn.execute(
        "SELECT project_id, count(DISTINCT (token_id, at)) AS calls_30d,"
        " coalesce(sum(chars_returned), 0)::bigint AS chars_30d FROM audit_log"
        f" WHERE token_id IS NOT NULL AND project_id IS NOT NULL AND at > {_WINDOW}"
        " GROUP BY project_id").fetchall()
    return {str(r["project_id"]): {"calls_30d": r["calls_30d"], "chars_30d": r["chars_30d"]} for r in rows}


def _llm_figures(models: list[dict]) -> dict:
    sums = {k: sum(m[k] for m in models) for k in ("prompt_30d", "completion_30d", "prompt", "completion")}
    return {**sums, "models": models}


def _row(p: dict, files: dict, papers: dict, tokens: dict, builds: dict, agents: dict) -> dict:
    pid = str(p["id"])
    return {
        "title_prefix": title_prefix(p["title"]),
        "owner": {"username": p["username"], "display_name": p["display_name"] or ""},
        "storage": {**files.get(pid, {"files": 0, "bytes": 0}),
                    "paper_files": papers.get(pid, {}).get("files", 0),
                    "paper_bytes": papers.get(pid, {}).get("bytes", 0)},
        "git_bytes": git_bytes(pid),
        "llm": _llm_figures(tokens.get(pid, [])),
        "builds": builds.get(pid, {"count_30d": 0, "ms_30d": 0, "ms_total": 0}),
        "agents": agents.get(pid, {"calls_30d": 0, "chars_30d": 0}),
    }


def overview(conn) -> dict:
    """Every project's figures (storage descending), the quotas, the disk space really used, and model
    usage tied to no project."""
    projects = conn.execute(
        "SELECT p.id, p.title, u.username, u.display_name FROM projects p JOIN users u ON u.id = p.owner_id"
        " WHERE p.deleted_at IS NULL"
    ).fetchall()
    files, papers, tokens = store.usage_by_project(conn), _papers(conn), _tokens(conn)
    builds, agents = _builds(conn), _agents(conn)
    rows = [_row(p, files, papers, tokens, builds, agents) for p in projects]
    rows.sort(key=lambda r: r["storage"]["bytes"] + r["storage"]["paper_bytes"], reverse=True)
    return {
        "window_days": WINDOW_DAYS,
        "git_cache_seconds": GIT_CACHE_SECONDS,
        "quota": {"project_max_mb": settings.project_max_mb, "project_max_files": settings.project_max_files,
                  "git_repo_max_mb": settings.git_repo_max_mb},
        "disk": _disk(conn),
        "projects": rows,
        "unattributed_llm": _llm_figures(tokens.get(None, [])),
    }
