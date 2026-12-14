"""Project files as sources (origin ``project_file``): the file stays the editable thing, the source
records versions of it.

A project file becomes a source once (``add_source {project_file}`` or the first ``file:<path>#…``
citation), snapshotted then. Later snapshots happen when the file is cited or added again, and in the
check sweep (``link_check.check_project``: the project has been quiet for 8 s): a new sha256 makes a
new version and the evidence follows it. Phase 1 takes text files as ``code`` sources; binary files
(images, data) join with their kinds.
"""

from __future__ import annotations

import logging

from .. import blobs, db
from ..access.common import AccessError
from ..writing import project as P
from . import follow, model

log = logging.getLogger(__name__)


def _file_bytes(conn, row: dict) -> bytes:
    if row["kind"] == "text":
        return P.read_text(conn, str(row["id"])).encode("utf-8")
    sha = conn.execute("SELECT sha256 FROM project_files WHERE id = %s", (row["id"],)).fetchone()["sha256"]
    return blobs.read(sha) if sha else b""


def _file_row(conn, project_id: str, path: str) -> dict:
    row = P.file_by_path(conn, project_id, path)
    if row is None or row["kind"] == "folder":
        raise AccessError(f"Project file {path!r} not found", "not_found", 404)
    if row["kind"] != "text":
        raise AccessError(f"{path} is a binary file; phase 1 cites text files (code) only",
                          "unsupported", 422)
    return row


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
    row = _file_row(conn, project_id, path)
    source = model.by_project_file(conn, project_id, str(row["id"]))
    if source is None:
        name = row["path"].rsplit("/", 1)[-1]
        source = model.create(conn, project_id, kind="code", name=name, origin="project_file",
                              created_by=user_id, created_via=via, project_file_id=str(row["id"]))
    snapshot(conn, source, user_id=user_id, via=via)
    return model.get(conn, project_id, str(source["id"]))


def snapshot_project(project_id: str) -> int:
    """Snapshot every project-file source of the project (the check sweep); returns new versions."""
    with db.connection() as conn:
        rows = conn.execute("SELECT id FROM sources WHERE project_id = %s AND origin = 'project_file' "
                            "AND removed_at IS NULL AND project_file_id IS NOT NULL",
                            (str(project_id),)).fetchall()
        made = 0
        for r in rows:
            made += snapshot(conn, model.get(conn, str(project_id), str(r["id"])))
        return made
