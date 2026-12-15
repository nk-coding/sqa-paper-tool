"""Project file tree: folders, live text files (content via ``ydocs.service``) and binary blobs.

Paths are project-relative (``paths.normalise``); parent folders are created implicitly.
Generated files (``generated`` set, e.g. the managed ``sqa-refs.bib``) are read-only for every
actor except ``origin='system'``. Every structural change marks the project dirty so the git
snapshot picks it up (text edits are marked by ydocs itself).

**Quota** (``check_quota``): every new entry and every binary write is checked against the project's
``PROJECT_MAX_FILES`` (files + folders) and ``PROJECT_MAX_MB`` (blob bytes of its binary files plus
the text being written) before a blob is stored; uploads, zips, git pushes, restores, agents and
copies all write through here. Concurrent writes may overshoot by what they add together.
"""

from __future__ import annotations

import psycopg

from .. import blobs
from ..config import settings
from . import paths, templates, textdocs
from .errors import Conflict, HasFiles, Invalid, NotFound, QuotaExceeded, ReadOnly
from .registry import (  # noqa: F401 - re-exported: ``projects.store`` is the public facade
    delete_project,
    get_project,
    insert_project,
    list_for_user,
    list_members,
    member_candidates,
    member_role,
    remove_member,
    require_project,
    role_rank,
    set_member,
    to_api,
    touch,
    update_project,
)

MAX_TEXT_BYTES = 8 * 1024 * 1024  # larger "text" uploads are stored as binaries
_FILE_COLS = "id, project_id, path, kind, sha256, size, mime, generated, created_by, created_at, updated_at"


def file_to_api(row: dict) -> dict:
    """``EditorFile`` shape (frontend/src/components/editor/context.ts)."""
    return {"id": str(row["id"]), "path": row["path"], "kind": row["kind"], "size": row["size"],
            "mime": row["mime"], "generated": row["generated"], "updated_at": row["updated_at"]}


def list_files(conn, project_id: str) -> list[dict]:
    return conn.execute(f"SELECT {_FILE_COLS} FROM project_files WHERE project_id = %s ORDER BY path",
                        (project_id,)).fetchall()


def get_file(conn, project_id: str, file_id: str) -> dict | None:
    return conn.execute(f"SELECT {_FILE_COLS} FROM project_files WHERE project_id = %s AND id = %s",
                        (project_id, file_id)).fetchone()


def require_file(conn, project_id: str, file_id: str) -> dict:
    row = get_file(conn, project_id, file_id)
    if row is None:
        raise NotFound("no such file")
    return row


def get_file_by_path(conn, project_id: str, path: str) -> dict | None:
    return conn.execute(f"SELECT {_FILE_COLS} FROM project_files WHERE project_id = %s AND path = %s",
                        (project_id, path)).fetchone()


def _is_system(actor) -> bool:
    return actor is not None and getattr(actor, "origin", None) == "system"


def check_writable(row: dict, actor=None) -> None:
    if row.get("generated") and not _is_system(actor):
        raise ReadOnly(f"{row['path']} is generated and read-only")


def ensure_parents(conn, project_id: str, path: str, user_id: str | None) -> None:
    """Create missing ancestor folders; an ancestor that is a file is a conflict."""
    for folder in paths.parents(path):
        existing = get_file_by_path(conn, project_id, folder)
        if existing is None:
            conn.execute(
                "INSERT INTO project_files (project_id, path, kind, created_by) VALUES (%s, %s, 'folder', %s)"
                " ON CONFLICT (project_id, path) DO NOTHING",
                (project_id, folder, user_id),
            )
        elif existing["kind"] != "folder":
            raise Conflict(f"{folder} is a file, not a folder")


# What the quota counts: entries (files + folders) and blob bytes of the binaries.
_USAGE_COLS = "count(*) AS files, coalesce(sum(size) FILTER (WHERE kind = 'binary'), 0)::bigint AS bytes"


def usage(conn, project_id: str) -> dict:
    """``{"files", "bytes"}``: entries (files + folders) and blob bytes of the project's binaries."""
    sql = f"SELECT {_USAGE_COLS} FROM project_files WHERE project_id = %s"
    return conn.execute(sql, (project_id,)).fetchone()


def usage_by_project(conn) -> dict[str, dict]:
    """:func:`usage` of every project in one query: ``{project_id: {"files", "bytes"}}``."""
    rows = conn.execute(f"SELECT project_id, {_USAGE_COLS} FROM project_files GROUP BY project_id").fetchall()
    return {str(r["project_id"]): {"files": r["files"], "bytes": r["bytes"]} for r in rows}


def check_quota(conn, project_id: str, add_bytes: int = 0, add_files: int = 0) -> None:
    """``QuotaExceeded`` (413) if adding ``add_bytes`` / ``add_files`` passes the project's quota."""
    used = usage(conn, project_id)
    if add_files > 0 and used["files"] + add_files > settings.project_max_files:
        raise QuotaExceeded(f"the project would have more than {settings.project_max_files} files")
    if add_bytes > 0 and used["bytes"] + add_bytes > settings.project_max_mb * 1024 * 1024:
        raise QuotaExceeded(f"the project would be larger than {settings.project_max_mb} MB")


def _insert(conn, project_id: str, path: str, kind: str, actor, **cols) -> dict:
    path = paths.normalise(path)
    if get_file_by_path(conn, project_id, path) is not None:
        raise Conflict(f"{path} already exists")
    new_parents = sum(1 for f in paths.parents(path) if get_file_by_path(conn, project_id, f) is None)
    check_quota(conn, project_id, cols.get("size") or cols.get("text_bytes") or 0, 1 + new_parents)
    user_id = getattr(actor, "user_id", None)
    ensure_parents(conn, project_id, path, user_id)
    mime = paths.mime_for(path, kind) if kind != "folder" else None
    try:
        with conn.transaction():
            row = conn.execute(
                "INSERT INTO project_files"
                " (project_id, path, kind, sha256, size, mime, generated, created_by)"
                f" VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING {_FILE_COLS}",
                (project_id, path, kind, cols.get("sha256"), cols.get("size"), mime,
                 cols.get("generated"), user_id),
            ).fetchone()
    except psycopg.errors.UniqueViolation as exc:
        raise Conflict(f"{path} already exists") from exc
    touch(conn, project_id)
    return row


def create_folder(conn, project_id: str, path: str, actor) -> dict:
    return _insert(conn, project_id, path, "folder", actor)


def create_text_file(conn, project_id: str, path: str, text: str, actor,
                     generated: str | None = None) -> dict:
    if generated and not _is_system(actor):
        raise ReadOnly("only the system may create generated files")
    row = _insert(conn, project_id, path, "text", actor, generated=generated,
                  text_bytes=len(text.encode("utf-8")))
    textdocs.create_text(conn, str(row["id"]), text, actor)
    return row


def write_text(conn, project_id: str, path: str, text: str, actor) -> dict:
    """Create a text file or replace the content of an existing one (minimal diff via ydocs)."""
    path = paths.normalise(path)
    row = get_file_by_path(conn, project_id, path)
    if row is None:
        return create_text_file(conn, project_id, path, text, actor)
    if row["kind"] != "text":
        raise Conflict(f"{path} exists and is not a text file")
    check_writable(row, actor)
    textdocs.replace_text(conn, str(row["id"]), text, actor)
    return row


def write_binary(conn, project_id: str, path: str, data: bytes, actor) -> dict:
    """Store ``data`` as a blob at ``path`` (new file or new content of an existing binary)."""
    path = paths.normalise(path)
    row = get_file_by_path(conn, project_id, path)
    if row is None:
        check_quota(conn, project_id, len(data), 1)  # before the blob is written
        return _insert(conn, project_id, path, "binary", actor, sha256=blobs.put(data), size=len(data))
    if row["kind"] != "binary":
        raise Conflict(f"{path} exists and is not a binary file")
    check_writable(row, actor)
    check_quota(conn, project_id, len(data) - (row["size"] or 0))
    sha = blobs.put(data)
    row = conn.execute(
        "UPDATE project_files SET sha256 = %s, size = %s, updated_at = now()"
        f" WHERE id = %s RETURNING {_FILE_COLS}",
        (sha, len(data), row["id"]),
    ).fetchone()
    touch(conn, project_id)
    return row


def insert_binary_row(conn, project_id: str, path: str, sha256: str, size: int, actor) -> dict:
    """A new binary file whose blob already exists (project copies share blobs, no byte copy)."""
    return _insert(conn, project_id, path, "binary", actor, sha256=sha256, size=size)


def as_text(path: str, data: bytes) -> str | None:
    """Text content if ``path`` has a text extension and ``data`` is UTF-8 without NULs, else None."""
    if not paths.is_text_name(path) or len(data) > MAX_TEXT_BYTES or b"\x00" in data:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def write_upload(conn, project_id: str, path: str, data: bytes, actor) -> dict:
    """One uploaded file: live text document for UTF-8 text names, blob otherwise."""
    text = as_text(path, data)
    if text is not None:
        return write_text(conn, project_id, path, text, actor)
    return write_binary(conn, project_id, path, data, actor)


def upload_zip(conn, project_id: str, folder: str, data: bytes, actor) -> dict:
    """Unpack a zip below ``folder`` ('' = project root); generated targets are skipped."""
    from . import zipio

    base = paths.normalise(folder) if folder.strip().strip("/") else ""
    written, skipped = [], []
    entries = zipio.unpack(data)
    check_quota(conn, project_id, sum(len(c) for _, c in entries if c), len(entries))
    for rel, content in entries:
        path = f"{base}/{rel}" if base else rel
        existing = get_file_by_path(conn, project_id, path)
        if existing is not None and existing["generated"]:
            skipped.append({"path": path, "reason": "read_only"})
        elif content is None:
            if existing is None:
                written.append(create_folder(conn, project_id, path, actor))
        else:
            written.append(write_upload(conn, project_id, path, content, actor))
    return {"files": written, "skipped": skipped}


def _subtree_clause() -> str:
    return "project_id = %(pid)s AND (path = %(old)s OR left(path, length(%(old)s) + 1) = %(old)s || '/')"


def _subtree(conn, project_id: str, path: str) -> list[dict]:
    return conn.execute(f"SELECT {_FILE_COLS} FROM project_files WHERE {_subtree_clause()}",
                        {"pid": project_id, "old": path}).fetchall()


def _move_main_path(conn, project_id: str, old: str, new: str) -> None:
    conn.execute(
        "UPDATE projects SET main_path = %(new)s || substr(main_path, length(%(old)s) + 1)"
        " WHERE id = %(pid)s AND (main_path = %(old)s"
        " OR left(main_path, length(%(old)s) + 1) = %(old)s || '/')",
        {"pid": project_id, "old": old, "new": new},
    )


def rename(conn, project_id: str, file_id: str, new_path: str, actor=None) -> dict:
    """Rename or move a file; a folder moves with all its children. Updates ``main_path``."""
    row = require_file(conn, project_id, file_id)
    new_path, old = paths.normalise(new_path), row["path"]
    if new_path == old:
        return row
    if new_path.startswith(old + "/"):
        raise Invalid("a folder cannot be moved into itself")
    for item in _subtree(conn, project_id, old):
        check_writable(item, actor)
    if get_file_by_path(conn, project_id, new_path) is not None:
        raise Conflict(f"{new_path} already exists")
    ensure_parents(conn, project_id, new_path, getattr(actor, "user_id", None))
    try:
        with conn.transaction():
            conn.execute(
                "UPDATE project_files SET path = %(new)s || substr(path, length(%(old)s) + 1),"
                f" updated_at = now() WHERE {_subtree_clause()}",
                {"pid": project_id, "old": old, "new": new_path},
            )
    except psycopg.errors.UniqueViolation as exc:
        raise Conflict(f"{new_path} already exists") from exc
    _move_main_path(conn, project_id, old, new_path)
    touch(conn, project_id)
    return require_file(conn, project_id, file_id)


def delete_file(conn, project_id: str, file_id: str, actor=None) -> list[str]:
    """Delete a file, or a folder with everything below it; returns the deleted paths."""
    row = require_file(conn, project_id, file_id)
    victims = _subtree(conn, project_id, row["path"])
    for item in victims:
        check_writable(item, actor)
    conn.execute(f"DELETE FROM project_files WHERE {_subtree_clause()}",
                 {"pid": project_id, "old": row["path"]})
    touch(conn, project_id)
    return [v["path"] for v in victims]


def read_raw(conn, row: dict) -> bytes:
    """Current content: live text (UTF-8) or blob bytes; folders have none."""
    if row["kind"] == "text":
        return textdocs.read_text(conn, str(row["id"])).encode("utf-8")
    if row["kind"] == "binary" and row["sha256"]:
        return blobs.path_for(row["sha256"]).read_bytes()
    return b""


def create_project(conn, owner_id: str, title: str, template: str, actor, *, manuscript: bool = True,
                   description: str = "") -> dict:
    """New project with the owner as member: with a manuscript the template's starter files, else a
    "related work only" project without files (the template is ignored)."""
    if manuscript and template not in templates.TEMPLATES:
        raise Invalid(f"template must be one of {', '.join(templates.TEMPLATES)}")
    project = insert_project(conn, title, owner_id, manuscript=manuscript, description=description)
    pid = str(project["id"])
    if manuscript:
        _template_files(conn, pid, template, project["title"], actor)
    return require_project(conn, pid)


def _template_files(conn, project_id: str, template: str, title: str, actor) -> None:
    """The template's starter files; paths that already exist are left alone."""
    for path, text, generated in templates.files_for(template, title):
        if conn.execute("SELECT 1 FROM project_files WHERE project_id = %s AND path = %s",
                        (project_id, path)).fetchone():
            continue
        create_text_file(conn, project_id, path, text, textdocs.system_actor() if generated else actor,
                         generated=generated)


def set_manuscript(conn, project_id: str, manuscript: bool, template: str | None, actor) -> dict:
    """Add a manuscript later (template files + ``sqa-refs.bib`` filled from the project's papers), or
    drop the flag of a project that has no files yet. A manuscript with files is never taken away
    (409 ``has_files``): nothing deletes files implicitly."""
    project = require_project(conn, project_id)
    if bool(project["manuscript"]) == manuscript:
        return project
    if manuscript:
        template = template or "article"
        if template not in templates.TEMPLATES:
            raise Invalid(f"template must be one of {', '.join(templates.TEMPLATES)}")
        conn.execute("UPDATE projects SET manuscript = true WHERE id = %s", (project_id,))
        _template_files(conn, project_id, template, project["title"], actor)
        from ..writing import refs

        refs.regenerate(conn, project_id)
    else:
        files = conn.execute("SELECT 1 FROM project_files WHERE project_id = %s LIMIT 1", (project_id,))
        if files.fetchone():
            raise HasFiles("the manuscript has files; delete them before turning the manuscript off")
        conn.execute("UPDATE projects SET manuscript = false WHERE id = %s", (project_id,))
    touch(conn, project_id)
    return require_project(conn, project_id)
