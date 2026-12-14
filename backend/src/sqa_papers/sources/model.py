"""Sources and their immutable, content-hashed versions (migration ``018_sources.sql``).

A version's bytes live in the blob store under their sha256 (identical bytes are stored once); the
row keeps size, mime, ``meta`` and, for some kinds, a ``text_layer``. Bytes that a source already had
make no new version: when they equal an older version (a revert), that version becomes the head again.
Keys come from the name (``eval.py`` → ``eval-py``, repeats ``-2``, ``-3``), are unique per project and
stay reserved after removal, like a paper's BibTeX key.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from psycopg.types.json import Jsonb

from .. import blobs
from ..access.common import AccessError
from . import address, resolve

KINDS = ("code", "data", "web", "note", "image", "html")
ORIGINS = ("upload", "project_file", "url", "artefact", "note")
MAX_NAME = 200


@lru_cache(maxsize=16)
def text_of(sha256: str) -> str:
    """The text of a version's bytes (cached by hash: a version never changes)."""
    return blobs.read(sha256).decode("utf-8-sig", "replace")


@dataclass(frozen=True)
class Version:
    id: str
    source_id: str
    seq: int
    sha256: str
    size: int
    mime: str
    meta: dict
    text_layer: Any
    created_at: Any
    created_via: str

    @classmethod
    def of(cls, row: dict) -> Version:
        return cls(str(row["id"]), str(row["source_id"]), int(row["seq"]), row["sha256"], int(row["size"]),
                   row["mime"], dict(row["meta"] or {}), row["text_layer"], row["created_at"],
                   row["created_via"])

    @property
    def short(self) -> str:
        return self.sha256[:address.VERSION_HEX]

    @property
    def data(self) -> bytes:
        return blobs.read(self.sha256)

    @property
    def text(self) -> str:
        return text_of(self.sha256)


_SELECT = ("SELECT s.*, v.seq AS head_seq, v.sha256 AS head_sha256, v.size AS head_size, "
           "v.created_at AS head_at, f.path AS file_path FROM sources s "
           "LEFT JOIN source_versions v ON v.id = s.head_version_id "
           "LEFT JOIN project_files f ON f.id = s.project_file_id")


def _is_uuid(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-fA-F]{8}-([0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}", value or ""))


def get(conn, project_id: str, ident: str, *, hide_confidential: bool = False,
        include_removed: bool = False) -> dict:
    """A source of the project by key or id; removed ones (and, for ``hide_confidential`` callers,
    confidential ones) answer not_found, so nothing probes them."""
    ident = str(ident or "").strip()
    col = "s.id" if _is_uuid(ident) else "s.key"
    row = conn.execute(f"{_SELECT} WHERE s.project_id = %s AND {col} = %s",
                       (str(project_id), ident if col == "s.id" else ident.lower())).fetchone()
    gone = row is None or (row["removed_at"] and not include_removed)
    if gone or (hide_confidential and row["confidential"]):
        raise AccessError(f"Source {ident!r} not found", "not_found", 404)
    return row


def list_rows(conn, project_id: str, *, hide_confidential: bool = False) -> list[dict]:
    sql = f"{_SELECT} WHERE s.project_id = %s AND s.removed_at IS NULL"
    if hide_confidential:
        sql += " AND NOT s.confidential"
    return conn.execute(sql + " ORDER BY lower(s.name), s.key", (str(project_id),)).fetchall()


def by_project_file(conn, project_id: str, file_id: str) -> dict | None:
    row = conn.execute(f"{_SELECT} WHERE s.project_id = %s AND s.project_file_id = %s "
                       "AND s.removed_at IS NULL", (str(project_id), str(file_id))).fetchone()
    return row


def versions(conn, source_id: str) -> list[Version]:
    rows = conn.execute("SELECT * FROM source_versions WHERE source_id = %s ORDER BY seq",
                        (str(source_id),)).fetchall()
    return [Version.of(r) for r in rows]


def version_by_id(conn, version_id: str) -> Version:
    row = conn.execute("SELECT * FROM source_versions WHERE id = %s", (str(version_id),)).fetchone()
    return Version.of(row)


def version(conn, source: dict, ref: str | None = None) -> Version:
    """The head (``ref`` None), ``v<n>`` by sequence number or a hex prefix (≥ 6) of the sha256."""
    ref = str(ref or "").strip().lower()
    if not ref:
        if not source.get("head_version_id"):
            raise AccessError(f"Source {source['key']!r} has no version yet", "not_found", 404)
        return version_by_id(conn, source["head_version_id"])
    if re.fullmatch(r"v[1-9][0-9]*", ref):
        rows = conn.execute("SELECT * FROM source_versions WHERE source_id = %s AND seq = %s",
                            (source["id"], int(ref[1:]))).fetchall()
    elif re.fullmatch(r"[0-9a-f]{6,64}", ref):
        rows = conn.execute("SELECT * FROM source_versions WHERE source_id = %s AND sha256 LIKE %s",
                            (source["id"], ref + "%")).fetchall()
    else:
        rows = []
    if len(rows) != 1:
        raise AccessError(f"Source {source['key']!r} has no version {ref!r}", "not_found", 404)
    return Version.of(rows[0])


def slug(name: str) -> str:
    """``eval.py`` → ``eval-py``; nothing usable → ``source``."""
    base = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:60].strip("-")
    return base or "source"


def derive_key(conn, project_id: str, name: str, wanted: str | None = None) -> str:
    """A free key (removed sources keep theirs): from ``wanted`` or the name, ``-2``, ``-3`` on repeats."""
    base = slug(wanted or name)
    taken = {r["key"] for r in conn.execute(
        "SELECT key FROM sources WHERE project_id = %s AND (key = %s OR key LIKE %s)",
        (str(project_id), base, base + "-%")).fetchall()}
    if base not in taken:
        return base
    n = 2
    while f"{base}-{n}" in taken:
        n += 1
    return f"{base}-{n}"


def create(conn, project_id: str, *, kind: str, name: str, origin: str, created_by: str | None,
           created_via: str, project_file_id: str | None = None, key: str | None = None,
           fmt: str = "") -> dict:
    """A new (open) source without versions; add one with :func:`add_version`."""
    resolve.for_kind(kind)
    name = (name or "").strip()[:MAX_NAME] or kind
    row = conn.execute(
        "INSERT INTO sources (project_id, key, kind, format, name, origin, project_file_id, created_by, "
        "created_via) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (str(project_id), derive_key(conn, project_id, name, key), kind, fmt or kind, name, origin,
         project_file_id, created_by, created_via)).fetchone()
    return get(conn, project_id, str(row["id"]))


def add_version(conn, source: dict, data: bytes, *, created_by: str | None, created_via: str,
                prepared: resolve.Prepared | None = None) -> tuple[Version, bool]:
    """Store ``data`` as the source's head; ``(version, changed)`` — unchanged when it is the head
    already. The kind's resolver validates the bytes first (format, size, encoding), unless the caller
    ``prepared`` them itself (a web fetch knows the content type)."""
    prepared = prepared or resolve.for_kind(source["kind"]).prepare(data, source["name"])
    sha = blobs.put(data)
    found = conn.execute("SELECT * FROM source_versions WHERE source_id = %s AND sha256 = %s",
                         (source["id"], sha)).fetchone()
    if found is None:
        found = conn.execute(
            "INSERT INTO source_versions (source_id, seq, sha256, size, mime, text_layer, meta, created_by, "
            "created_via) SELECT %s, coalesce(max(seq), 0) + 1, %s, %s, %s, %s, %s, %s, %s "
            "FROM source_versions WHERE source_id = %s RETURNING *",
            (source["id"], sha, len(data), prepared.mime,
             Jsonb(prepared.text_layer) if prepared.text_layer is not None else None, Jsonb(prepared.meta),
             created_by, created_via, source["id"])).fetchone()
    elif str(found["id"]) == str(source.get("head_version_id")):
        return Version.of(found), False
    conn.execute("UPDATE sources SET head_version_id = %s, format = %s, updated_at = now() WHERE id = %s",
                 (found["id"], prepared.format, source["id"]))
    return Version.of(found), True


def remove(conn, source: dict) -> None:
    conn.execute("UPDATE sources SET removed_at = now(), updated_at = now() WHERE id = %s", (source["id"],))


def set_confidential(conn, source: dict, confidential: bool) -> None:
    """Only members call this (parity: excluded). A project file is in the tree, git and zips anyway,
    so its flag stays open (locked)."""
    if source["origin"] == "project_file" and confidential:
        raise AccessError("A project file source stays open: the file is in the project tree, git and "
                          "zips anyway.", "locked", 409)
    conn.execute("UPDATE sources SET confidential = %s, updated_at = now() WHERE id = %s",
                 (bool(confidential), source["id"]))
