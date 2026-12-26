"""A project copy's sources (``projects.copying``, ADR 2): every source with all its versions, so the
copied claims keep their source evidence.

- Each source keeps its key, kind, format, name, origin, URL, settings (a table's ``row_key``),
  confidential flag (a confidential one is ``confidential_locked`` in the copy, ADR 3 §7), creation facts
  and removal (a removed source stays removed, its key reserved: lost
  evidence still names it). A project-file source points at the copy's file of the same path.
- Each version keeps its sequence number, content hash, text layer and ``meta`` (web fetch facts). The
  bytes are not copied: the blob store is content-addressed (``blobs.put`` stores identical bytes once
  and nothing deletes a blob), so both projects' versions read the same blob.
- What vision models said about a version (``source_vision``) comes along.
- A web source's fetch state is kept without its job: a fetch that was queued or running for the
  original is recorded as failed in the copy (refetch it there); nothing is fetched by copying.
- :func:`copy_evidence` copies ``claim_source_evidence`` of the copied claims with the new claim, source
  and version ids; selectors, span hashes, ``state`` and the previous version stay, so every
  fingerprint key ``src:<source id>=<span sha256>`` has its twin in the copy.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from psycopg.types.json import Jsonb

from .web import BUSY

COPIED_WHILE_FETCHING = "The project was copied while this link was being fetched; refetch it."


@dataclass
class Copied:
    sources: dict[str, str] = field(default_factory=dict)   # original source id → copy's
    versions: dict[str, str] = field(default_factory=dict)  # original version id → copy's


def _pairs(mapping: dict[str, str]) -> tuple[list[str], list[str]]:
    return list(mapping), list(mapping.values())


def _settings(settings: dict | None) -> dict:
    out = dict(settings or {})
    fetch = {k: v for k, v in (out.get("fetch") or {}).items() if k != "job_id"}
    if fetch.get("state") in BUSY:
        fetch.update(state="failed", code="failed", error=COPIED_WHILE_FETCHING)
    if fetch:
        out["fetch"] = fetch
    return out


def _file_in_copy(conn, dst: str, path: str | None) -> str | None:
    from ..projects import store

    found = store.get_file_by_path(conn, dst, path) if path else None
    return str(found["id"]) if found else None


def _copy_source(conn, row: dict, dst: str) -> str:
    new = conn.execute(
        "INSERT INTO sources (project_id, key, kind, format, name, detail, origin, project_file_id, url, "
        "confidential, confidential_locked, settings, created_by, created_via, created_at, updated_at, "
        "removed_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "RETURNING id",
        (dst, row["key"], row["kind"], row["format"], row["name"], row["detail"], row["origin"],
         _file_in_copy(conn, dst, row["file_path"]), row["url"], row["confidential"], row["confidential"],
         Jsonb(_settings(row["settings"])), row["created_by"], row["created_via"], row["created_at"],
         row["updated_at"], row["removed_at"])).fetchone()
    return str(new["id"])


def _copy_versions(conn, old_id: str, new_id: str) -> dict[str, str]:
    olds = conn.execute("SELECT id, seq FROM source_versions WHERE source_id = %s", (old_id,)).fetchall()
    news = conn.execute(
        "INSERT INTO source_versions (source_id, seq, sha256, size, mime, text_layer, meta, created_by, "
        "created_via, created_at) SELECT %s, seq, sha256, size, mime, text_layer, meta, created_by, "
        "created_via, created_at FROM source_versions WHERE source_id = %s RETURNING id, seq",
        (new_id, old_id)).fetchall()
    by_seq = {r["seq"]: str(r["id"]) for r in news}
    return {str(r["id"]): by_seq[r["seq"]] for r in olds}


def copy_sources(conn, src: str, dst: str) -> Copied:
    """Copy every source of project ``src`` (removed ones too) into ``dst``, whose files exist already."""
    out = Copied()
    rows = conn.execute("SELECT s.*, f.path AS file_path FROM sources s "
                        "LEFT JOIN project_files f ON f.id = s.project_file_id "
                        "WHERE s.project_id = %s ORDER BY s.created_at, s.key", (src,)).fetchall()
    for row in rows:
        new_id = _copy_source(conn, row, dst)
        out.sources[str(row["id"])] = new_id
        out.versions.update(_copy_versions(conn, str(row["id"]), new_id))
        if row["head_version_id"]:
            conn.execute("UPDATE sources SET head_version_id = %s WHERE id = %s",
                         (out.versions[str(row["head_version_id"])], new_id))
    if out.versions:
        conn.execute(
            "INSERT INTO source_vision (version_id, region, model, description, created_at) "
            "SELECT m.new, v.region, v.model, v.description, v.created_at FROM source_vision v "
            "JOIN unnest(%s::uuid[], %s::uuid[]) AS m(old, new) ON m.old = v.version_id",
            _pairs(out.versions))
    return out


def copy_evidence(conn, claims: dict[str, str], copied: Copied) -> int:
    """Copy the source evidence of the claims ``claims`` (original id → copy's id); its row count."""
    if not claims or not copied.sources:
        return 0
    cur = conn.execute(
        "INSERT INTO claim_source_evidence (claim_id, source_id, selector, version_id, span_sha256, state, "
        "prev_version_id, prev_selector, note, added_by, added_via, added_at) "
        "SELECT c.new, s.new, e.selector, v.new, e.span_sha256, e.state, pv.new, e.prev_selector, e.note, "
        "e.added_by, e.added_via, e.added_at FROM claim_source_evidence e "
        "JOIN unnest(%s::uuid[], %s::uuid[]) AS c(old, new) ON c.old = e.claim_id "
        "JOIN unnest(%s::uuid[], %s::uuid[]) AS s(old, new) ON s.old = e.source_id "
        "JOIN unnest(%s::uuid[], %s::uuid[]) AS v(old, new) ON v.old = e.version_id "
        "LEFT JOIN unnest(%s::uuid[], %s::uuid[]) AS pv(old, new) ON pv.old = e.prev_version_id",
        (*_pairs(claims), *_pairs(copied.sources), *_pairs(copied.versions), *_pairs(copied.versions)))
    return cur.rowcount
