"""Project files as sources (origin ``project_file``): the file stays the editable thing, the source
records versions of it.

A project file becomes a source once (``add_source {project_file}`` or the first ``file:<path>#…``
citation), snapshotted then. Later snapshots happen when the file is cited or added again, and in the
check sweep (``link_check.check_project``: the project has been quiet for 8 s): a new sha256 makes a
new version and the evidence follows it. The kind comes from the name (``resolve.kind_for_name``):
CSV/TSV, JSON and logs are ``data`` (large ones are binary project files, read from the blob store),
other text files ``code``, PNG/JPEG/WebP files ``image``; other binary files join with their kinds.
"""

from __future__ import annotations

import logging

from .. import blobs, db
from ..access.common import AccessError
from ..writing import project as P
from . import follow, model, resolve

log = logging.getLogger(__name__)


def _file_bytes(conn, row: dict) -> bytes:
    if row["kind"] == "text":
        return P.read_text(conn, str(row["id"])).encode("utf-8")
    sha = conn.execute("SELECT sha256 FROM project_files WHERE id = %s", (row["id"],)).fetchone()["sha256"]
    return blobs.read(sha) if sha else b""


def _file_row(conn, project_id: str, path: str) -> tuple[dict, str]:
    """The project file and the kind of source it becomes (text: data by its name, else code; binary
    files by their name, so a PNG is an image and a binary file no kind takes is refused, never code)."""
    row = P.file_by_path(conn, project_id, path)
    if row is None or row["kind"] == "folder":
        raise AccessError(f"Project file {path!r} not found", "not_found", 404)
    kind = resolve.kind_for_name(row["path"], default="")
    if row["kind"] == "text":
        return row, "data" if kind == "data" else "code"
    if not kind or kind == "code":
        raise AccessError(f"{path} is a binary file that no source kind takes (text, data, PNG, JPEG, WebP)",
                          "unsupported", 422)
    return row, kind


def snapshot(conn, source: dict, *, user_id: str | None = None, via: str = "system") -> bool:
    """Record the project file's current content as the head; True when it made a new head (its
    evidence followed). A file that is gone or no longer valid for the kind keeps the last version."""
    if not source.get("project_file_id"):
        return False
    row = conn.execute("SELECT id, path, kind FROM project_files WHERE id = %s",
                       (source["project_file_id"],)).fetchone()
    if row is None or row["kind"] == "folder":
        return False
    try:
        with conn.transaction():
            _version, changed = model.add_version(conn, source, _file_bytes(conn, row), created_by=user_id,
                                                  created_via=via)
    except AccessError as exc:
        log.info("source %s: %s not snapshotted: %s", source["key"], row["path"], exc.detail)
        return False
    if changed:
        follow.follow_source(conn, model.get(conn, str(source["project_id"]), str(source["id"])))
    return changed


def ensure(conn, project_id: str, path: str, *, user_id: str | None, via: str) -> dict:
    """The source of a project file (created once), snapshotted now."""
    row, kind = _file_row(conn, project_id, path)
    source = model.by_project_file(conn, project_id, str(row["id"]))
    if source is None:
        name = row["path"].rsplit("/", 1)[-1]
        resolve.for_kind(kind).prepare(_file_bytes(conn, row), name)  # bad bytes: no source
        source = model.create(conn, project_id, kind=kind, name=name, origin="project_file",
                              created_by=user_id, created_via=via, project_file_id=str(row["id"]))
    snapshot(conn, source, user_id=user_id, via=via)
    return model.get(conn, project_id, str(source["id"]))


def snapshot_project(project_id: str) -> int:
    """Snapshot every project-file source of the project (the check sweep); returns new versions.

    One short transaction per source: a new version moves its evidence and marks the project's claims
    changed (``UPDATE projects``), and every live-editor update writes the same project row, so a single
    transaction across all sources would hold that row lock while it reads and stores every file."""
    with db.connection() as conn:
        ids = [str(r["id"]) for r in conn.execute(
            "SELECT id FROM sources WHERE project_id = %s AND origin = 'project_file' "
            "AND removed_at IS NULL AND project_file_id IS NOT NULL", (str(project_id),)).fetchall()]
    made = 0
    for source_id in ids:
        with db.connection() as conn:
            try:
                source = model.get(conn, str(project_id), source_id)
            except AccessError:  # removed since the list was read
                continue
            made += snapshot(conn, source)
    return made
