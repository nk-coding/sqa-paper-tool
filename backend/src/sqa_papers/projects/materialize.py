"""The live sources of a project as bytes (for compile, git snapshots and the zip download)."""

from __future__ import annotations

from .. import blobs
from . import store


def files(conn, project_id: str, *, lazy_binaries: bool = False) -> list[dict]:
    """``[{path, kind, data, file_id, generated}]`` sorted by path; text via ``ydocs.read_text``
    (UTF-8), binaries from the blob store, folders with ``data=b""``.

    ``lazy_binaries`` (the streamed zip download): binaries get ``data=None`` and ``blob`` = the blob's
    path and ``size``, so the caller streams them instead of holding the whole project in memory.
    The same for every caller (ADR 10: the complete sqa-refs.bib for tokens and guests too)."""
    out = []
    for row in store.list_files(conn, str(project_id)):
        entry = {"path": row["path"], "kind": row["kind"], "file_id": str(row["id"]),
                 "generated": row["generated"]}
        if lazy_binaries and row["kind"] == "binary" and row["sha256"]:
            entry.update(data=None, blob=blobs.path_for(row["sha256"]), size=row["size"] or 0)
        else:
            entry["data"] = store.read_raw(conn, row)
        out.append(entry)
    return out
