"""Test support for the git bridge guards (``test_git_*.py``).

The modules the git bridge calls lazily (projects, ydocs) are replaced by small Postgres-backed
stand-ins with the same interface: a text file's content is the newest ``ydoc_updates`` row
(UTF-8 text instead of a Yjs update). ``git_server`` serves the history API and the
smart-HTTP routes with uvicorn on a free port so the real ``git`` CLI can talk to it.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import os
import socket
import subprocess
import sys
import threading
import time
import types
import uuid
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import pytest
from fastapi import FastAPI, HTTPException, Request

from sqa_papers import blobs, db

EVENTS: list[tuple[str, str, dict]] = []
REANCHORED: list[str] = []
CLAIMS: dict[str, bytes] = {}
ROLES = ("viewer", "commenter", "editor", "owner")


@dataclass(frozen=True)
class Actor:
    origin: str
    user_id: str | None = None
    token_id: str | None = None
    share_link_id: str | None = None


# --- ydocs.service stand-in -------------------------------------------------------------

def _append(conn, file_id, text: str, actor: Actor) -> int:
    row = conn.execute(
        "INSERT INTO ydoc_updates (file_id, update, origin, user_id) VALUES (%s, %s, %s, %s) RETURNING id",
        (str(file_id), text.encode(), actor.origin, actor.user_id),
    ).fetchone()
    conn.execute("UPDATE projects SET dirty_at = coalesce(dirty_at, now()), updated_at = now()"
                 " WHERE id = (SELECT project_id FROM project_files WHERE id = %s)", (str(file_id),))
    return row["id"]


def read_text(conn, file_id) -> str:
    row = conn.execute("SELECT update FROM ydoc_updates WHERE file_id = %s ORDER BY id DESC LIMIT 1",
                       (str(file_id),)).fetchone()
    return bytes(row["update"]).decode() if row else ""


def replace_text(conn, file_id, new_text: str, actor: Actor) -> int | None:
    return None if read_text(conn, file_id) == new_text else _append(conn, file_id, new_text, actor)


def max_update_id(conn, project_id) -> int:
    return conn.execute(
        "SELECT coalesce(max(y.id), 0) AS m FROM ydoc_updates y JOIN project_files f ON f.id = y.file_id"
        " WHERE f.project_id = %s", (str(project_id),)).fetchone()["m"]


# --- projects.store / materialize / events stand-ins ------------------------------------

def _touch(conn, project_id) -> None:
    conn.execute("UPDATE projects SET dirty_at = coalesce(dirty_at, now()) WHERE id = %s", (str(project_id),))


def get_file_by_path(conn, project_id, path):
    return conn.execute("SELECT * FROM project_files WHERE project_id = %s AND path = %s",
                        (str(project_id), path)).fetchone()


def create_text_file(conn, project_id, path, text, actor, generated=None):
    row = conn.execute("INSERT INTO project_files (project_id, path, kind, generated)"
                       " VALUES (%s, %s, 'text', %s) RETURNING *",
                       (str(project_id), path, generated)).fetchone()
    _append(conn, row["id"], text, actor)
    return row


def write_binary(conn, project_id, path, data, actor):
    sha = blobs.put(data)
    _touch(conn, project_id)
    return conn.execute(
        "INSERT INTO project_files (project_id, path, kind, sha256, size)"
        " VALUES (%s, %s, 'binary', %s, %s)"
        " ON CONFLICT (project_id, path) DO UPDATE SET sha256 = excluded.sha256, size = excluded.size"
        " RETURNING *", (str(project_id), path, sha, len(data))).fetchone()


def delete_file(conn, project_id, file_id):
    conn.execute("DELETE FROM project_files WHERE id = %s", (str(file_id),))
    _touch(conn, project_id)


def rename(conn, project_id, file_id, new_path):
    conn.execute("UPDATE project_files SET path = %s WHERE id = %s", (new_path, str(file_id)))
    _touch(conn, project_id)


def files(conn, project_id) -> list[dict]:
    rows = conn.execute("SELECT * FROM project_files WHERE project_id = %s ORDER BY path",
                        (str(project_id),)).fetchall()
    out = []
    for r in rows:
        data = None
        if r["kind"] == "text":
            data = read_text(conn, r["id"]).encode()
        elif r["kind"] == "binary":
            data = blobs.path_for(r["sha256"]).read_bytes()
        out.append({"path": r["path"], "kind": r["kind"], "data": data, "file_id": str(r["id"]),
                    "generated": r["generated"]})
    return out


def publish(conn, project_id, kind, data) -> None:
    EVENTS.append((str(project_id), kind, data))


def export_claims(conn, project_id) -> bytes | None:
    return CLAIMS.get(str(project_id))


def import_claims(conn, project_id, data: bytes, user_id: str | None = None,
                  base: bytes | None = None) -> None:
    CLAIMS[str(project_id)] = data


def reanchor_project(conn, project_id) -> dict:
    REANCHORED.append(str(project_id))
    return {}


# --- projects.access stand-in -----------------------------------------------------------

@dataclass(frozen=True)
class ProjectViewer:
    project_id: str
    role: str
    user: object | None

    def can(self, min_role: str) -> bool:
        return ROLES.index(self.role) >= ROLES.index(min_role)


def project_viewer(min_role: str):
    """Test gate: header ``X-Test-User`` (user id) + membership role."""

    def dependency(request: Request, project_id: UUID) -> ProjectViewer:
        uid = request.headers.get("x-test-user")
        if not uid:
            raise HTTPException(401, detail={"detail": "no user", "code": "unauthorized"})
        with db.connection() as conn:
            row = conn.execute("SELECT role FROM project_members WHERE project_id = %s AND user_id = %s",
                               (str(project_id), uid)).fetchone()
        if row is None:
            raise HTTPException(404, detail={"detail": "no such project", "code": "not_found"})
        viewer = ProjectViewer(str(project_id), row["role"], types.SimpleNamespace(id=uid))
        if not viewer.can(min_role):
            raise HTTPException(403, detail={"detail": "role too low", "code": "forbidden"})
        return viewer

    dependency.__auth_gate__ = True  # type: ignore[attr-defined]
    return dependency


def resolve_share_token(conn, token: str) -> dict | None:
    parts = token.split("_")
    if len(parts) != 4 or parts[:2] != ["sqa", "share"]:
        return None
    row = conn.execute("SELECT id, project_id, role, secret_hash FROM project_share_links"
                       " WHERE prefix = %s AND revoked_at IS NULL", (parts[2],)).fetchone()
    if row is None or row["secret_hash"] != hashlib.sha256(parts[3].encode()).hexdigest():
        return None
    return {"id": row["id"], "project_id": row["project_id"], "role": row["role"]}


from sqa_papers.projects import paths as _paths  # noqa: E402  (imported before any stub replaces the package)

STUBS = {
    "sqa_papers.ydocs": {"Actor": Actor},
    "sqa_papers.ydocs.service": {"Actor": Actor, "read_text": read_text, "replace_text": replace_text,
                                 "max_update_id": max_update_id},
    "sqa_papers.projects": {},
    "sqa_papers.projects.store": {"get_file_by_path": get_file_by_path, "create_text_file": create_text_file,
                                  "write_binary": write_binary, "delete_file": delete_file, "rename": rename},
    # Pure path rules (file kinds, MIME types): the real ones.
    "sqa_papers.projects.paths": {"is_text_name": _paths.is_text_name, "mime_for": _paths.mime_for},
    "sqa_papers.projects.materialize": {"files": files},
    "sqa_papers.projects.events": {"publish": publish},
    "sqa_papers.projects.access": {"project_viewer": project_viewer,
                                   "resolve_share_token": resolve_share_token},
    "sqa_papers.anchors": {"reanchor_project": reanchor_project},
    "sqa_papers.writing": {},
    "sqa_papers.writing.sidecar": {"export_claims": export_claims, "import_claims": import_claims},
}


# SQA_GIT_TESTS_REAL=1 runs the guards against the real stream A/B/F modules instead
# (only the stub-specific assertions on EVENTS/REANCHORED/CLAIMS then do not apply).
REAL = os.environ.get("SQA_GIT_TESTS_REAL") == "1"


def install_stubs(mp: pytest.MonkeyPatch) -> None:
    if REAL:
        return
    for name, attrs in STUBS.items():
        module = types.ModuleType(name)
        module.__dict__.update(attrs)
        mp.setitem(sys.modules, name, module)


# --- data helpers -----------------------------------------------------------------------

def make_user(name: str | None = None) -> dict:
    from sqa_papers.auth import users

    return users.create_user(name or f"u{uuid.uuid4().hex[:8]}", "password123", display_name="")


def git_token(user: dict, project: dict) -> str:
    """A ``git``-scoped token of ``user`` for ``project`` (tokens belong to one project)."""
    from sqa_papers.auth import tokens

    return tokens.create_token(str(user["id"]), "git", ["git"], None, project_id=str(project["id"]))["secret"]


def personal_token(user: dict, days: int = 180) -> dict:
    """``{token, secret}`` of a personal git token of ``user`` (ADR 13)."""
    from sqa_papers.auth import git_tokens

    with db.connection() as conn:
        return git_tokens.create(conn, str(user["id"]), "laptop", days)


def _mod(name: str):
    """The module the git bridge sees under ``name`` (stub or real)."""
    return importlib.import_module(name)


def actor(origin: str, user_id=None):
    return _mod("sqa_papers.ydocs.service").Actor(origin, str(user_id) if user_id else None)


def add_text(conn, project_id, path: str, text: str, by, generated=None) -> dict:
    return _mod("sqa_papers.projects.store").create_text_file(conn, str(project_id), path, text, by,
                                                              generated=generated)


def make_project(owner: dict, files_: dict[str, str] | None = None, **members: str) -> dict:
    slug = f"p-{uuid.uuid4().hex[:8]}"
    with db.connection() as conn:
        project = conn.execute("INSERT INTO projects (slug, title, owner_id) VALUES (%s, %s, %s)"
                               " RETURNING *", (slug, slug, owner["id"])).fetchone()
        conn.execute("INSERT INTO project_members VALUES (%s, %s, 'owner')", (project["id"], owner["id"]))
        for user_id, role in members.items():
            conn.execute("INSERT INTO project_members VALUES (%s, %s, %s)", (project["id"], user_id, role))
        for path, text in (files_ or {}).items():
            add_text(conn, project["id"], path, text, actor("user", owner["id"]))
    return project


def share_token(project: dict, role: str) -> str:
    if REAL:
        with db.connection() as conn:
            return _mod("sqa_papers.projects.share").create_link(conn, str(project["id"]), role, "", None,
                                                                 None)["token"]
    prefix, secret = uuid.uuid4().hex[:12], uuid.uuid4().hex
    with db.connection() as conn:
        conn.execute("INSERT INTO project_share_links (project_id, role, prefix, secret_hash)"
                     " VALUES (%s, %s, %s, %s)",
                     (project["id"], role, prefix, hashlib.sha256(secret.encode()).hexdigest()))
    return f"sqa_share_{prefix}_{secret}"


def live_text(project: dict, path: str) -> str | None:
    with db.connection() as conn:
        row = _mod("sqa_papers.projects.store").get_file_by_path(conn, str(project["id"]), path)
        return _mod("sqa_papers.ydocs.service").read_text(conn, str(row["id"])) if row else None


def edit_live(project: dict, path: str, text: str, user: dict) -> None:
    with db.connection() as conn:
        row = _mod("sqa_papers.projects.store").get_file_by_path(conn, str(project["id"]), path)
        _mod("sqa_papers.ydocs.service").replace_text(conn, str(row["id"]), text, actor("user", user["id"]))


# --- git client + server ----------------------------------------------------------------

def git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    env = {"PATH": os.environ["PATH"], "HOME": str(cwd), "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_TERMINAL_PROMPT": "0", "GIT_AUTHOR_NAME": "Pusher", "GIT_AUTHOR_EMAIL": "p@example.org",
           "GIT_COMMITTER_NAME": "Pusher", "GIT_COMMITTER_EMAIL": "p@example.org"}
    proc = subprocess.run(["git", "-c", "init.defaultBranch=main", *args], cwd=cwd, env=env,
                          capture_output=True, text=True, check=False, timeout=60)
    if check and proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed:\n{proc.stdout}\n{proc.stderr}")
    return proc


def build_app() -> FastAPI:
    from sqa_papers.api import errors
    from sqa_papers.api.routes import git_http, project_history

    importlib.reload(project_history)
    app = FastAPI()
    errors.install(app)
    app.include_router(project_history.router, prefix="/api")
    app.include_router(git_http.root_router)
    return app


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def served(app: FastAPI):
    """``base_url`` of ``app`` served by uvicorn in a thread until the block ends."""
    import uvicorn

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(5)


@pytest.fixture(scope="module")
def git_server(temp_db):
    """``(base_url, app)``: stubs installed, uvicorn serving in a thread for this module."""
    with pytest.MonkeyPatch.context() as mp:
        install_stubs(mp)
        app = build_app()
        with served(app) as base:
            yield base, app
    from sqa_papers.api.routes import project_history

    importlib.reload(project_history)


@pytest.fixture(scope="module")
def real_git_server(temp_db):
    """``base_url`` of the git routes over the real projects, live documents, anchors and claims
    (no stand-ins): for guards about what a push does to annotations."""
    with served(build_app()) as base:
        yield base
