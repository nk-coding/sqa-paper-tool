"""Storing an uploaded file in a project: one file (text becomes a live document, anything else a blob)
or a ``.zip`` unpacked below a folder. Shared by the upload route and the agents' ``upload_project_file``;
publishes the ``files`` project event."""

from __future__ import annotations

from . import events, store


def is_zip(filename: str, data: bytes) -> bool:
    return filename.lower().endswith(".zip") and data[:4] == b"PK\x03\x04"


def save(conn, project_id: str, path: str, filename: str, data: bytes, actor) -> dict:
    """``{"files": [file api rows], "skipped": [{path, reason}]}``. A zip unpacks below ``path``
    (a folder, '' = root) unless ``path`` itself ends in ``.zip``."""
    if is_zip(filename, data) and not path.lower().endswith(".zip"):
        result = store.upload_zip(conn, project_id, path, data, actor)
        files = [store.file_to_api(r) for r in result["files"]]
        skipped = result["skipped"]
    else:
        files, skipped = [store.file_to_api(store.write_upload(conn, project_id, path, data, actor))], []
    paths = [f["path"] for f in files][:50]
    events.publish(conn, project_id, "files", {"action": "uploaded", "paths": paths})
    return {"files": files, "skipped": skipped}
