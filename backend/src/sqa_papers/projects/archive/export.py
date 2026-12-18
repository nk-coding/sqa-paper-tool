"""Writing a project archive (ADR 8 §1, §2): every exported table streamed as JSON lines, the blobs the
rows name, the people, the git history as a bundle, the manifest and the signature."""

from __future__ import annotations

import hashlib
import json
import logging
import tempfile
import time
import zipfile
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path

from ... import blobs, db
from ...config import settings
from ...gitrepo import git
from ...gitrepo import repo as repo_mod
from ...housekeeping import BLOB_REFERENCES
from . import people, signature
from .catalogue import describe, latest_migration
from .reading import BUNDLE, MANIFEST, PEOPLE
from .tables import ROOT, TABLES, Table

log = logging.getLogger(__name__)
_CHUNK = 1 << 20
Progress = Callable[[str, int, int], None]


class _Writer:
    """A zip being written; remembers the sha256 of every entry for the signature."""

    def __init__(self, path: Path) -> None:
        self.zf = zipfile.ZipFile(path, "w", allowZip64=True)
        self.hashes: dict[str, str] = {}

    def write(self, name: str, chunks: Iterable[bytes], compress: bool = True) -> None:
        info = zipfile.ZipInfo(name, date_time=time.localtime()[:6])
        info.compress_type = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
        digest = hashlib.sha256()
        with self.zf.open(info, "w", force_zip64=True) as out:
            for chunk in chunks:
                digest.update(chunk)
                out.write(chunk)
        self.hashes[name] = digest.hexdigest()

    def json(self, name: str, value) -> None:
        self.write(name, [json.dumps(value, ensure_ascii=False, indent=1, default=str).encode()])

    def file(self, name: str, path: Path) -> None:
        def chunks() -> Iterator[bytes]:
            with path.open("rb") as fh:
                while chunk := fh.read(_CHUNK):
                    yield chunk
        self.write(name, chunks(), compress=False)

    def close(self) -> None:
        self.zf.writestr(signature.ENTRY, signature.sign(self.hashes))
        self.zf.close()


def _lines(conn, sql: str, params: dict, counter: list[int]) -> Iterator[bytes]:
    with conn.cursor(name=f"archive_{counter[0]}") as cur:
        cur.itersize = 500
        cur.execute(sql, params)
        batch: list[str] = []
        for row in cur:
            batch.append(row["j"])
            counter[1] += 1
            if len(batch) >= 200:
                yield ("\n".join(batch) + "\n").encode()
                batch = []
        if batch:
            yield ("\n".join(batch) + "\n").encode()


def _select(conn, name: str, where: str, order: str = "") -> str:
    cols = ", ".join(f"t.{c}" for c in describe(conn, name).stored)
    return (f"SELECT row_to_json(x)::text AS j FROM (SELECT {cols} FROM {name} t WHERE {where}"
            + (f" ORDER BY {order}" if order else "") + ") x")


def _table(conn, writer: _Writer, n: int, spec: Table | None, project_id: str) -> int:
    counter = [n, 0]
    name = spec.name if spec else ROOT
    sql = _select(conn, spec.name, spec.where, spec.order) if spec else _select(conn, ROOT, "t.id = %(p)s")
    writer.write(f"tables/{name}.jsonl", _lines(conn, sql, {"p": project_id}, counter))
    return counter[1]


def _blob_shas(conn, project_id: str) -> list[str]:
    exported = {s.name: s for s in TABLES}
    union = " UNION ".join(f"SELECT t.{col} AS sha FROM {table} t WHERE {exported[table].where}"
                           f" AND t.{col} IS NOT NULL" for table, col in BLOB_REFERENCES if table in exported)
    return sorted(r["sha"] for r in conn.execute(union, {"p": project_id}).fetchall())


def _blobs(writer: _Writer, shas: list[str], progress: Progress | None) -> list[str]:
    missing = []
    for n, sha in enumerate(shas, 1):
        path = blobs.path_for(sha)
        if path.exists():
            writer.file(f"blobs/{sha}", path)
        else:
            missing.append(sha)
        if progress and n % 20 == 0:
            progress("files", n, len(shas))
    if missing:
        log.warning("export: %d blobs named by rows are missing from the store", len(missing))
    return missing


def _bundle(writer: _Writer, project_id: str) -> bool:
    repo = repo_mod.path(project_id)
    if not (repo / "HEAD").exists() or not git.text(repo, "for-each-ref", "--count=1"):
        return False
    with tempfile.TemporaryDirectory(dir=settings.data_dir) as tmp:
        target = Path(tmp) / "project.bundle"
        git.run(repo, "bundle", "create", "--quiet", str(target), "--all")
        writer.file(BUNDLE, target)
    return True


def _confidential(conn, project_id: str) -> dict:
    row = conn.execute(
        "SELECT (SELECT count(*) FROM project_papers WHERE project_id = %(p)s AND confidential) AS papers,"
        " (SELECT count(*) FROM sources WHERE project_id = %(p)s AND confidential) AS sources",
        {"p": project_id}).fetchone()
    return {"papers": row["papers"], "sources": row["sources"]}


def _manifest(conn, project: dict, exporter: str, counts: dict, extra: dict) -> dict:
    return {"format": signature.FORMAT, "version": signature.VERSION,
            "instance": signature.instance_id(conn), "exported_at": datetime.now(UTC).isoformat(),
            "exporter": exporter, "migration": latest_migration(conn),
            "embed_model": settings.embed_model or None,
            "project": {"id": str(project["id"]), "title": project["title"], "slug": project["slug"]},
            "rows": counts, "confidential": _confidential(conn, str(project["id"])), **extra}


def export_project(project_id: str, exporter_id: str, target: Path, progress: Progress | None = None) -> dict:
    """Write the archive of the project to ``target`` (atomically); returns the manifest. One snapshot
    (repeatable read) covers every table. Writes the ``project.export`` audit row."""
    part = target.with_name(target.name + ".part")
    with db.connection() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        project = conn.execute("SELECT id, title, slug FROM projects WHERE id = %s", (project_id,)).fetchone()
        exporter = conn.execute("SELECT username FROM users WHERE id = %s", (exporter_id,)).fetchone()
        writer = _Writer(part)
        try:
            counts = {ROOT: _table(conn, writer, 0, None, project_id)}
            for n, spec in enumerate(TABLES, 1):
                counts[spec.name] = _table(conn, writer, n, spec, project_id)
                if progress:
                    progress("tables", n, len(TABLES))
            writer.json(PEOPLE, people.collect(conn, project_id))
            shas = _blob_shas(conn, project_id)
            missing = _blobs(writer, shas, progress)
            extra = {"blobs": len(shas) - len(missing), "missing_blobs": missing,
                     "git": _bundle(writer, project_id)}
            manifest = _manifest(conn, project, exporter["username"] if exporter else "", counts, extra)
            writer.json(MANIFEST, manifest)
            writer.close()
        except BaseException:
            writer.zf.close()
            part.unlink(missing_ok=True)
            raise
        _audit(conn, exporter_id, project_id, "project.export", manifest, target.name)
    part.replace(target)
    return manifest


def _audit(conn, user_id: str, project_id: str, tool: str, manifest: dict, file_name: str) -> None:
    from ...access import audit as audit_log

    detail = audit_log.clean_detail({"confidential_papers": manifest["confidential"]["papers"],
                                     "confidential_sources": manifest["confidential"]["sources"],
                                     "file": file_name, "instance": manifest.get("instance"),
                                     "title": manifest["project"]["title"]})
    conn.execute("INSERT INTO audit_log (user_id, tool, project_id, detail) VALUES (%s, %s, %s, %s::jsonb)",
                 (user_id, tool, project_id, json.dumps(detail)))
