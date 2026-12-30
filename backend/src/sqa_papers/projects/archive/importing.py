"""Importing a project archive as a new project of the importer (ADR 8 §2, §3, §5).

Order: the archive is checked (names, sizes, manifest), every entry hashed and every blob stored
(content-addressed, checked against its name), the git bundle fetched into the new project's
repository; then one transaction makes the project row and writes every table, parents first, through
one id map (``idmap``, ``rows``), sets the three cyclic references, restores or invites people, moves
the fingerprints to the new ids, clears vectors of another embedding model and writes the audit row.
Nothing of a failed import stays but blobs and a repository nobody references (housekeeping)."""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from ... import db, jobs
from ...config import settings
from ...gitrepo import git
from ...gitrepo import repo as repo_mod
from ..errors import ProjectError
from ..registry import check_patch, insert_project
from . import fingerprints, people, signature
from .catalogue import describe, latest_migration
from .export import _audit
from .idmap import IdMap
from .reading import BUNDLE, PEOPLE, Archive, Refused
from .rows import Rewriter, plan
from .tables import ROOT, TABLES, Table

log = logging.getLogger(__name__)
Progress = Callable[[str, int, int], None]
BATCH_ROWS = 500
# The new project's own values, not the archive's (ADR 8 §2); it starts unarchived and quiet.
_OWN_COLUMNS = {"id", "slug", "owner_id", "created_at", "updated_at", "archived", "auto_archived_at",
                "auto_archive_baseline", "autobuild_since", "deleted_at", "git_synced_upto", "title",
                "manuscript", "description"}


def _check(conn, archive: Archive) -> None:
    unknown = archive.tables() - {ROOT, *(t.name for t in TABLES)}
    if unknown:
        raise Refused(f"the archive holds tables this instance does not know: {', '.join(sorted(unknown))}")
    migration = archive.manifest.get("migration")
    ours = latest_migration(conn) or ""
    if isinstance(migration, str) and migration > ours:
        raise Refused(f"the archive comes from a newer instance (schema {migration}, here {ours})")


def _batches(rows: Iterable[dict]) -> Iterator[list[dict]]:
    batch: list[dict] = []
    for row in rows:
        batch.append(row)
        if len(batch) >= BATCH_ROWS:
            yield batch
            batch = []
    if batch:
        yield batch


def _insert(conn, table: str, stored: list[str], rows: list[dict]) -> None:
    if not rows:
        return
    present = set().union(*rows)
    cols = ", ".join(c for c in stored if c in present)
    conn.execute(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM jsonb_populate_recordset(NULL::{table}, "
                 "%s::jsonb)", (json.dumps(rows),))


def _allocator(conn, sequence: str | None):
    def allocate(n: int) -> list[int]:
        if sequence is None:
            raise Refused("a numbered key without a sequence")
        rows = conn.execute("SELECT nextval(%s) AS v FROM generate_series(1, %s)", (sequence, n)).fetchall()
        return sorted(r["v"] for r in rows)
    return allocate


def _table(conn, archive: Archive, spec: Table, rewriter: Rewriter) -> tuple[int, int]:
    info = describe(conn, spec.name)
    p, kept, dropped = plan(info, spec), 0, 0
    for batch in _batches(archive.rows(spec.name)):
        rewriter.keys(p, batch, _allocator(conn, info.sequence))
        out = [r for r in (rewriter.row(p, row) for row in batch) if r is not None]
        _insert(conn, spec.name, info.stored, out)
        kept, dropped = kept + len(out), dropped + len(batch) - len(out)
    return kept, dropped


def _deferred(conn, rewriter: Rewriter) -> None:
    """The cyclic references (``papers.current_file_id``, ``sources.head_version_id``,
    ``items.parent_id``), once every row exists."""
    grouped: dict[tuple[str, str, str], list[tuple]] = defaultdict(list)
    for table, column, key, ref, old in rewriter.deferred:
        new = rewriter.ids.get(ref, old)
        if key is not None and new is not None:
            grouped[(table, column, ref)].append((key, new))
    for (table, column, _ref), pairs in grouped.items():
        info = describe(conn, table)
        types = ["bigint" if info.columns[c].udt == "int8" else "uuid" for c in (info.pk[0], column)]
        conn.execute(f"UPDATE {table} t SET {column} = v.new FROM unnest(%s::{types[0]}[], %s::{types[1]}[])"
                     f" AS v(k, new) WHERE t.{info.pk[0]} = v.k",
                     ([k for k, _ in pairs], [n for _, n in pairs]))


def _root(archive: Archive) -> dict:
    rows = list(archive.rows(ROOT))
    if len(rows) != 1:
        raise Refused("the archive must hold exactly one project row")
    return rows[0]


def _new_project(conn, root: dict, project_id: str, importer: str, ids: IdMap) -> None:
    try:
        insert_project(conn, str(root.get("title") or "Imported project"), importer,
                       manuscript=root.get("manuscript") is not False,
                       description=str(root.get("description") or ""), project_id=project_id)
    except ProjectError as exc:
        raise Refused(f"the project row is not valid: {exc.detail}") from exc
    ids.add(ROOT, root.get("id"), project_id)


def _project_values(conn, root: dict, project_id: str, rewriter: Rewriter, git_ok: bool) -> None:
    info = describe(conn, ROOT)
    own = {k: v for k, v in root.items() if k not in _OWN_COLUMNS}
    own.update(_checked(own))
    values = rewriter.row(plan(info, Table(ROOT, "")), own) or {}
    if not git_ok or not repo_mod.verify_commit(repo_mod.path(project_id), values.get("git_head") or ""):
        values["git_head"] = None
    values["git_synced_upto"] = rewriter.ids.monotone("ydoc_updates", root.get("git_synced_upto"))
    sets = ", ".join(f"{c} = r.{c}" for c in values)
    conn.execute(f"UPDATE projects p SET {sets}, auto_archive_baseline = now()"
                 " FROM jsonb_populate_record(NULL::projects, %s::jsonb) r WHERE p.id = %s",
                 (json.dumps(values), project_id))


def _checked(own: dict) -> dict:
    """The fields a settings change checks (main file, engine, settings, auto-archive) checked the same
    way: an archive sets nothing an owner could not set in the project settings."""
    names = ("main_path", "engine", "settings", "auto_archive_days")
    fields = {k: own[k] for k in names if own.get(k) is not None}
    try:
        return check_patch(fields)
    except ProjectError as exc:
        raise Refused(f"the project row is not valid: {exc.detail}") from exc


def _git(archive: Archive, project_id: str) -> bool:
    """The history into the new project's repository (commits keep their hashes, so ``git_head`` and
    the named versions stay valid)."""
    if not archive.has(BUNDLE):
        return False
    repo = repo_mod.ensure(project_id)
    with tempfile.TemporaryDirectory(dir=settings.data_dir) as tmp:
        bundle = Path(tmp) / "in.bundle"
        archive.extract(BUNDLE, bundle)
        try:
            git.run(repo, "bundle", "verify", "--quiet", str(bundle))
            git.run(repo, "-c", "fetch.fsckObjects=true", "fetch", "--quiet", str(bundle),
                    "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*",
                    "+refs/backup/*:refs/backup/*")
        except git.GitError as exc:
            raise Refused("the git history in the archive is damaged") from exc
    return True


def _embeddings(conn, project_id: str, keep: bool) -> str:
    """``kept`` | ``queued`` (another model: vectors cleared while writing, papers queued) | ``cleared``
    (no model here) | ``none`` (no vectors to begin with)."""
    if keep:
        return "kept"
    papers = [str(r["paper_id"]) for r in conn.execute(
        "SELECT DISTINCT c.paper_id FROM chunks c JOIN papers p ON p.id = c.paper_id"
        " WHERE p.project_id = %s AND c.embedding IS NULL", (project_id,)).fetchall()]
    if not papers:
        return "none"
    if not settings.embed_model:
        return "cleared"
    for paper_id in papers:
        jobs.enqueue("embed_missing", {"paper_id": paper_id}, conn=conn)
    return "queued"


def _trust(archive: Archive, hashes: dict[str, str], admin: bool) -> tuple[bool, str]:
    if signature.verify(hashes, archive.text(signature.ENTRY)):
        return True, "signed"
    if admin:
        return True, "admin"
    return False, "unsigned" if not archive.has(signature.ENTRY) else "not_verified"


def _write(conn, archive: Archive, project_id: str, importer: str, trusted: bool,
           progress: Progress | None, git_ok: bool) -> dict:
    """Everything inside the import's one transaction; returns the report's body."""
    raw = archive.json(PEOPLE, list) if archive.has(PEOPLE) else []
    who = people.match(conn, raw, importer, trusted)
    ids = IdMap()
    for old, new in who.users.items():
        ids.add("users", old, new)
    root = _root(archive)
    _new_project(conn, root, project_id, importer, ids)
    manifest = archive.manifest
    keep = "embed_model" in manifest and manifest["embed_model"] == (settings.embed_model or None)
    rewriter = Rewriter(ids, who, project_id, archive.blob_names(), keep)
    rows, dropped = {}, {}
    for n, spec in enumerate(TABLES, 1):
        rows[spec.name], dropped[spec.name] = _table(conn, archive, spec, rewriter)
        if progress:
            progress("tables", n, len(TABLES))
    _deferred(conn, rewriter)
    _project_values(conn, root, project_id, rewriter, git_ok)
    body = people.restore(conn, project_id, who, trusted)
    fingerprints.carry(conn, project_id, ids)
    body.update(rows=rows, dropped={k: v for k, v in dropped.items() if v},
                embeddings=_embeddings(conn, project_id, keep))
    return body


def import_archive(path: Path, importer_id: str, *, admin: bool = False,
                   progress: Progress | None = None) -> dict:
    """Import the archive at ``path`` as a new project owned by ``importer_id``; returns the report
    (raises ``Refused`` for an archive that cannot be imported). ``admin``: the importer is an admin (or
    the command line), so people are matched as members even without a valid signature (§5)."""
    project_id = str(uuid.uuid4())
    with Archive(path) as archive:
        with db.connection() as conn:
            _check(conn, archive)
        hashes = archive.hash_and_store(progress)
        trusted, why = _trust(archive, hashes, admin)
        git_ok = _git(archive, project_id)
        try:
            with db.connection() as conn:
                body = _write(conn, archive, project_id, importer_id, trusted, progress, git_ok)
                manifest = archive.manifest
                report = _report(conn, project_id, manifest, trusted, why, git_ok, body)
                _audit(conn, importer_id, project_id, "project.import", _audited(conn, project_id, manifest),
                       path.name)
        except BaseException:
            shutil.rmtree(repo_mod.path(project_id), ignore_errors=True)
            raise
    log.info("project archive imported as %s (%s)", project_id, why)
    return report


def _audited(conn, project_id: str, manifest: dict) -> dict:
    row = conn.execute(
        "SELECT (SELECT count(*) FROM project_papers WHERE project_id = %(p)s AND confidential) AS papers,"
        " (SELECT count(*) FROM sources WHERE project_id = %(p)s AND confidential) AS sources",
        {"p": project_id}).fetchone()
    project = manifest.get("project") if isinstance(manifest.get("project"), dict) else {}
    return {"confidential": {"papers": row["papers"], "sources": row["sources"]},
            "instance": manifest.get("instance"), "project": {"title": project.get("title")}}


def _report(conn, project_id: str, manifest: dict, trusted: bool, why: str, git_ok: bool, body: dict) -> dict:
    project = conn.execute("SELECT id, slug, title FROM projects WHERE id = %s", (project_id,)).fetchone()
    here = signature.instance_id(conn)
    return {"project": {"id": str(project["id"]), "slug": project["slug"], "title": project["title"]},
            "trusted": trusted, "trust": why,
            "same_instance": bool(here) and manifest.get("instance") == here,
            "exported_at": manifest.get("exported_at"), "exporter": manifest.get("exporter"),
            "git": git_ok, **body}
