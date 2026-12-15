"""The papers a project holds (``project_papers``): list, add (identifier, title, PDF, reuse), change, remove.

The shared store (:mod:`.papers`) deduplicates by DOI / arXiv id / file sha256. A project links an
existing store row only if it is *reusable* — held non-confidentially by some project, or bare
metadata nobody holds (:func:`.access.visibility.reusable_sql`). Otherwise the project gets its own
copy (:func:`.papers.create_copy`), so a confidential PDF never reaches another project and nothing
tells which project or person holds the original. "Wanted" = a project paper without a ready PDF.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from psycopg.types.json import Jsonb

from . import identifiers, papers
from .access.visibility import project_paper, reusable_for

SOURCES = ("upload", "reuse", "search", "bibtex", "agent", "migrated")
PROJECT_FIELDS = {"note"}  # the confidential flag only through set_confidential (audited)
WANTED_STATES = ("registered", "failed")
_BRIEF = ("title", "authors", "year", "doi", "arxiv_id", "state")
_HIDDEN = ("created_by",)  # who created a store row (maybe in another project) stays invisible

_LIST_SQL = """
SELECT p.id, p.ref, p.title, p.authors, p.year, p.venue, p.abstract, p.doi, p.arxiv_id, p.state,
       p.metadata, p.current_file_id, p.created_at, p.updated_at, f.page_count, f.version AS file_version,
       pp.source, pp.confidential, pp.confidential_locked, pp.note, pp.added_at, pp.added_by, pp.bibtex_key,
       p.state IN ('registered', 'failed') AS wanted,
       (SELECT k.key FROM project_bib_keys k WHERE k.project_id = pp.project_id AND k.paper_id = p.id
         ORDER BY (k.source = 'managed') DESC, k.key LIMIT 1) AS key,
       (SELECT count(*) FROM claims c WHERE c.project_id = pp.project_id AND (
           EXISTS (SELECT 1 FROM claim_evidence e WHERE e.claim_id = c.id AND e.paper_id = p.id)
           OR c.cite_keys && ARRAY(SELECT k.key FROM project_bib_keys k
                                    WHERE k.project_id = pp.project_id AND k.paper_id = p.id))) AS claim_count
  FROM project_papers pp JOIN papers p ON p.id = pp.paper_id
  LEFT JOIN paper_files f ON f.id = p.current_file_id
 WHERE pp.project_id = %s"""


@dataclass
class Added:
    row: dict
    reused: bool    # an existing store paper (with whatever PDF/analysis it has) was linked
    created: bool   # a new store row was made
    already: bool = False  # the project held it before


def _public(row: dict | None, *, external: bool = False) -> dict | None:
    if row is None:
        return None
    out = {k: v for k, v in row.items() if k not in _HIDDEN}
    if external:
        out.pop("added_by", None)
    return out


# ── read ──────────────────────────────────────────────────────────────────────────────


def list_for(conn, project_id: str, *, external: bool = False, state: str = "", q: str = "") -> list[dict]:
    """The project's papers (externals: without confidential ones), newest first or by relevance."""
    sql, params = _LIST_SQL, [str(project_id)]
    if external:
        sql += " AND NOT pp.confidential"
    if state == "wanted":
        sql += " AND p.state IN ('registered', 'failed')"
    elif state:
        sql += " AND p.state = %s"
        params.append(state)
    order = " ORDER BY pp.added_at DESC, p.title"
    if q.strip():
        like = f"%{q.strip()}%"
        sql += (" AND (p.search_tsv @@ websearch_to_tsquery('english', %s) OR p.title ILIKE %s"
                " OR p.ref ILIKE %s OR p.authors::text ILIKE %s OR pp.note ILIKE %s)")
        params += [q, like, like, like, like]
        order = " ORDER BY ts_rank(p.search_tsv, websearch_to_tsquery('english', %s)) DESC, pp.added_at DESC"
        params.append(q)
    return [_public(r, external=external) for r in conn.execute(sql + order, params).fetchall()]


def get_for(conn, project_id: str, paper_id: str, *, external: bool = False) -> dict | None:
    """One project paper with its file versions; None if the project does not hold it (or hides it)."""
    sql = _LIST_SQL + " AND p.id = %s" + (" AND NOT pp.confidential" if external else "")
    row = conn.execute(sql, (str(project_id), str(paper_id))).fetchone()
    if row is None:
        return None
    row["files"] = conn.execute(
        """SELECT id, version, sha256, size, page_count, status, error, uploaded_at, processed_at
           FROM paper_files WHERE paper_id = %s ORDER BY version DESC""", (str(paper_id),)).fetchall()
    row["aliases"] = [r["alias"] for r in conn.execute(
        "SELECT alias FROM paper_aliases WHERE paper_id = %s ORDER BY kind, alias", (str(paper_id),))]
    return _public(row, external=external)


def ready_ids(conn, project_id: str, *, external: bool = False) -> list[str]:
    """Analysed papers of the project (the related-work search scope)."""
    hidden = " AND NOT pp.confidential" if external else ""
    return [str(r["paper_id"]) for r in conn.execute(
        "SELECT pp.paper_id FROM project_papers pp JOIN papers p ON p.id = pp.paper_id "
        f"WHERE pp.project_id = %s AND p.state = 'ready'{hidden}", (str(project_id),))]


def lookup(conn, project_id: str, *, identifier: str = "", sha256: str = "") -> dict:
    """The reuse prompt: does a paper this project may link exist? Never says who holds it."""
    ids = papers.by_sha256(conn, sha256.strip().lower()) if sha256 else papers.candidate_ids(conn, identifier)
    for pid in ids:
        if reusable_for(conn, project_id, pid):
            paper = papers.get(conn, pid)
            return {"exists": True, "in_project": project_paper(conn, project_id, pid) is not None,
                    "paper": {k: paper.get(k) for k in _BRIEF}}
    return {"exists": False, "in_project": False, "paper": None}


# ── add ───────────────────────────────────────────────────────────────────────────────


def link(conn, project_id: str, paper_id: str, *, user_id: str | None, source: str,
         confidential: bool = False, note: str = "", bibtex_key: str | None = None,
         entry: dict | None = None) -> bool:
    """Hold ``paper_id`` in the project (True if newly linked); BibTeX data of a re-import is refreshed."""
    if source not in SOURCES:
        raise ValueError(f"unknown source {source!r}")
    row = conn.execute(
        """INSERT INTO project_papers (project_id, paper_id, added_by, source, confidential, note,
                                       bibtex_key, entry)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (project_id, paper_id) DO UPDATE
           SET bibtex_key = coalesce(EXCLUDED.bibtex_key, project_papers.bibtex_key),
               entry = coalesce(EXCLUDED.entry, project_papers.entry)
           RETURNING (xmax = 0) AS inserted""",
        (str(project_id), str(paper_id), user_id, source, confidential, note or "", bibtex_key,
         Jsonb(entry) if entry is not None else None),
    ).fetchone()
    conn.execute("UPDATE projects SET updated_at = now() WHERE id = %s", (str(project_id),))
    return bool(row["inserted"])


def store_paper(conn, project_id: str, raw: str, *, user_id: str | None,
                title: str = "") -> tuple[dict, bool]:
    """The store row this project should hold for ``raw``: one it holds, else a reusable one, else a
    new row (a private copy when the work exists but may not be shared). Returns ``(paper, created)``."""
    ident = papers.check_input(raw, title)
    ids = papers.candidate_ids(conn, raw) + (papers.candidate_ids(conn, title) if title else [])
    ids = list(dict.fromkeys(ids))
    for pid in ids:
        if project_paper(conn, project_id, pid):
            return papers.get(conn, pid), False
    for pid in ids:
        if reusable_for(conn, project_id, pid):
            return papers.get(conn, pid), False
    if ident and ident.kind == "sqa":
        raise papers.PaperError(f"unknown internal id: {raw}")
    name = title or ("" if ident else raw)
    if ids:
        return papers.create_copy(conn, ident=ident, title=name, user_id=user_id), True
    return papers.create(conn, ident=ident, title=name, user_id=user_id), True


def add(conn, project_id: str, raw: str, *, user_id: str | None, title: str = "",
        source: str = "search", note: str = "") -> Added:
    """Add a paper by DOI / arXiv id / internal id / title (agents: ``source='agent'``)."""
    paper, created = store_paper(conn, project_id, raw, user_id=user_id, title=title)
    return _hold(conn, project_id, paper, created, user_id=user_id, source=source, note=note)


def add_by_sha(conn, project_id: str, sha256: str, *, user_id: str | None,
               upload: bool = False) -> Added | None:
    """Link the paper whose PDF has this hash, if the project may (the reuse prompt's "use it");
    ``upload``: the hash is of a PDF just uploaded (see :func:`starts_confidential`)."""
    for pid in papers.by_sha256(conn, sha256.strip().lower()):
        if reusable_for(conn, project_id, pid):
            paper = papers.get(conn, pid)
            return _hold(conn, project_id, paper, False, user_id=user_id, source="reuse",
                         confidential=upload and starts_confidential(paper))
    return None


def starts_confidential(paper: dict) -> bool:
    """Decision 2026-12-11 (docs/PLAN.md §10): a paper added by a public identifier starts
    non-confidential; an uploaded PDF without a resolvable public identifier (DOI, arXiv id) starts
    confidential, so an unpublished manuscript is never handed whole to agent tokens by default.
    Editors toggle it."""
    return not (paper.get("doi") or paper.get("arxiv_id"))


def _hold(conn, project_id: str, paper: dict, created: bool, *, user_id: str | None, source: str,
          note: str = "", confidential: bool = False, **bib: Any) -> Added:
    pid = str(paper["id"])
    held_elsewhere = not created and conn.execute(
        "SELECT 1 FROM project_papers WHERE paper_id = %s AND project_id <> %s LIMIT 1",
        (pid, str(project_id))).fetchone() is not None
    if held_elsewhere and source in ("search", "upload"):
        source = "reuse"
    inserted = link(conn, project_id, pid, user_id=user_id, source=source, note=note,
                    confidential=confidential, **bib)
    return Added(get_for(conn, project_id, pid), reused=held_elsewhere and inserted, created=created,
                 already=not inserted)


# ── upload ────────────────────────────────────────────────────────────────────────────


def upload(conn, project_id: str, data: bytes, *, user_id: str | None, paper_id: str | None = None) -> dict:
    """Add a PDF: with ``paper_id`` it becomes that project paper's PDF; otherwise a PDF the store
    already has (same sha256) links the existing paper and analysis, else it is matched to a paper by
    DOI / arXiv id / title in the file, else a new paper is made. Ingest is queued for new files."""
    pdf = papers.store_pdf(data)
    if paper_id:
        return _upload_to(conn, project_id, str(paper_id), pdf, user_id)
    again = add_by_sha(conn, project_id, pdf.sha, user_id=user_id, upload=True)
    if again is not None:
        return _upload_result(again, duplicate=True)
    ids, found, title = papers.match_pdf(conn, pdf.path)
    target = next((pid for pid in ids if reusable_for(conn, project_id, pid)), None)
    created = target is None
    paper = papers.get(conn, target) if target else papers.new_for_pdf(conn, found, title, user_id,
                                                                     copy=bool(ids))
    result = papers.attach_file(conn, str(paper["id"]), pdf, user_id=user_id, found=found)
    added = _hold(conn, project_id, result.paper, created, user_id=user_id, source="upload",
                  confidential=starts_confidential(result.paper))
    return _upload_result(added, duplicate=result.duplicate, file_id=result.file_id)


def _upload_to(conn, project_id: str, paper_id: str, pdf: papers.StoredPdf, user_id: str | None) -> dict:
    """The PDF of a project paper (e.g. a wanted one). A confidential project paper whose store row
    other projects hold gets its own copy first, so the confidential PDF stays in this project."""
    own = project_paper(conn, project_id, paper_id)
    if own is None:
        raise papers.PaperError("unknown paper")
    target = paper_id
    shared = conn.execute("SELECT 1 FROM project_papers WHERE paper_id = %s AND project_id <> %s LIMIT 1",
                          (paper_id, str(project_id))).fetchone()
    if own["confidential"] and shared:
        target = str(_split_off(conn, project_id, paper_id, own, user_id)["id"])
    result = papers.attach_file(conn, target, pdf, user_id=user_id)
    row = get_for(conn, project_id, target)
    return {**row, "file_id": result.file_id, "duplicate": result.duplicate, "reused": False,
            "created": target != paper_id}


def _split_off(conn, project_id: str, paper_id: str, own: dict, user_id: str | None) -> dict:
    """Move this project's link from a shared store row to a private copy of the same work."""
    old = papers.get(conn, paper_id)
    ident = identifiers.parse(old["doi"] or old["arxiv_id"] or "")
    copy = papers.create_copy(conn, ident=ident, title=old["title"], user_id=user_id)
    conn.execute("UPDATE project_papers SET paper_id = %s WHERE project_id = %s AND paper_id = %s",
                 (copy["id"], str(project_id), paper_id))
    conn.execute("UPDATE project_bib_keys SET paper_id = %s WHERE project_id = %s AND paper_id = %s",
                 (copy["id"], str(project_id), paper_id))
    return copy


def _upload_result(added: Added, *, duplicate: bool, file_id: str | None = None) -> dict:
    row = added.row
    current = str(row["current_file_id"]) if row.get("current_file_id") else None
    return {**row, "file_id": file_id or current,
            "duplicate": duplicate, "reused": added.reused, "created": added.created}


# ── change / remove ───────────────────────────────────────────────────────────────────


def update(conn, project_id: str, paper_id: str, fields: dict[str, Any]) -> dict | None:
    """The project note and the shared bibliographic fields of the paper (the flag: set_confidential)."""
    if project_paper(conn, project_id, paper_id) is None:
        return None
    own = {k: v for k, v in fields.items() if k in PROJECT_FIELDS and v is not None}
    if own:
        sets = ", ".join(f"{k} = %s" for k in own)
        conn.execute(f"UPDATE project_papers SET {sets} WHERE project_id = %s AND paper_id = %s",
                     [*own.values(), str(project_id), str(paper_id)])
    shared = {k: v for k, v in fields.items() if k in papers.EDITABLE}
    if shared:
        papers.update(conn, str(paper_id), shared)
    return get_for(conn, project_id, paper_id)


def set_confidential(conn, project_id: str, paper_id: str, user_id: str | None, confidential: bool, *,
                     confirm: bool = False) -> bool:
    """Flip a project paper's flag (people only; ``projects.confidentiality``: un-flagging needs
    ``confirm``, a copy's locked paper stays confidential, every flip is audited). Whether it changed."""
    from .projects import confidentiality

    row = conn.execute(
        "SELECT pp.confidential, pp.confidential_locked, p.title FROM project_papers pp"
        " JOIN papers p ON p.id = pp.paper_id WHERE pp.project_id = %s AND pp.paper_id = %s FOR UPDATE OF pp",
        (str(project_id), str(paper_id))).fetchone()
    if row is None or user_id is None:
        return False
    if not confidentiality.check(row["confidential"], confidential, locked=row["confidential_locked"],
                                 confirm=confirm):
        return False
    conn.execute("UPDATE project_papers SET confidential = %s WHERE project_id = %s AND paper_id = %s",
                 (bool(confidential), str(project_id), str(paper_id)))
    confidentiality.record(conn, str(project_id), user_id, "paper", str(paper_id), row["title"] or "",
                           bool(confidential))
    return True


def remove(conn, project_id: str, paper_id: str) -> bool:
    """Drop the paper from the project (the store keeps it; its managed key stays reserved)."""
    row = conn.execute(
        "DELETE FROM project_papers WHERE project_id = %s AND paper_id = %s RETURNING paper_id",
        (str(project_id), str(paper_id))).fetchone()
    return row is not None
