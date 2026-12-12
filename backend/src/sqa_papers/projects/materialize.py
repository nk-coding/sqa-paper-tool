"""The live sources of a project as bytes (for compile, git snapshots and the zip download)."""

from __future__ import annotations

from . import store


def files(conn, project_id: str, *, external: bool = False) -> list[dict]:
    """``[{path, kind, data, file_id, generated}]`` sorted by path; text via ``ydocs.read_text``
    (UTF-8), binaries from the blob store, folders with ``data=b""``.

    ``external`` (downloads by agent tokens and guests): the generated sqa-refs.bib leaves out
    confidential papers (``writing.refs.external_files``)."""
    out = []
    for row in store.list_files(conn, str(project_id)):
        out.append({"path": row["path"], "kind": row["kind"], "data": store.read_raw(conn, row),
                    "file_id": str(row["id"]), "generated": row["generated"]})
    if external:
        from ..writing import refs

        out = refs.external_files(conn, str(project_id), out)
    return out
