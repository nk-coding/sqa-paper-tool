"""The papers a project holds (``project_papers``): list, add (identifier, title, PDF), change, remove.

Every paper row belongs to one project (ADR 3 §2, ``papers.project_id``; the database refuses a link,
key or evidence row to another project's paper). Adding by DOI / arXiv id / title finds the project's
own row or creates one from the public metadata lookup; it never brings another project's row, PDF or
metadata, and nothing tells whether another project has the paper. An uploaded PDF always lands on
the project's own row (a new one, or the one named by ``paper_id``); identifiers found in it are only
suggestions. Only its analysis is reused when the same bytes were analysed before
(:mod:`.ingest.handlers`). "Wanted" = a project paper without a ready PDF.

The flag at the start (:func:`starts_confidential`, docs/develop/ingest.md): a member's paper added by
identifier starts open, an uploaded PDF without a confirmed public identifier confidential, and a paper
an agent token adds (``by_agent``) confidential unless the agent uploads its PDF itself
(:func:`settle_awaited_pdf`). Only members flip it later (:func:`set_confidential`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from psycopg.types.json import Jsonb

from . import papers
from .access.visibility import project_paper
from .ingest.gaps import missing_layers

SOURCES = ("upload", "reuse", "search", "bibtex", "agent", "migrated")
PROJECT_FIELDS = {"note"}  # the confidential flag only through set_confidential (audited)
WANTED_STATES = ("registered", "failed")
_BRIEF = ("title", "authors", "year", "doi", "arxiv_id", "state")
_HIDDEN = ("created_by", "project_id")  # internal: who made the row, the owning project (the caller's)

_LIST_SQL = """
SELECT p.id, p.ref, p.title, p.authors, p.year, p.venue, p.abstract, p.doi, p.arxiv_id, p.state,
       p.metadata, p.current_file_id, p.created_at, p.updated_at, f.page_count, f.version AS file_version,
       pp.source, pp.confidential, pp.confidential_locked, pp.note, pp.added_at, pp.added_by, pp.bibtex_key,
       p.state IN ('registered', 'failed') AS wanted,
       (SELECT k.key FROM project_bib_keys k WHERE k.project_id = pp.project_id AND k.paper_id = p.id
         ORDER BY (k.source = 'managed') DESC, k.key LIMIT 1) AS key,
       (SELECT count(*) FROM claims c WHERE c.project_id = pp.project_id AND c.deleted_at IS NULL AND (
           EXISTS (SELECT 1 FROM claim_evidence e WHERE e.claim_id = c.id AND e.paper_id = p.id)
           OR c.cite_keys && ARRAY(SELECT k.key FROM project_bib_keys k
                                    WHERE k.project_id = pp.project_id AND k.paper_id = p.id))) AS claim_count
  FROM project_papers pp JOIN papers p ON p.id = pp.paper_id
  LEFT JOIN paper_files f ON f.id = p.current_file_id
 WHERE pp.project_id = %s"""


@dataclass
class Added:
    row: dict
    reused: bool    # always False since ADR 3 §2 (kept in the API shape)
    created: bool   # a new row was made
    already: bool = False  # the project held it before


def _public(row: dict | None, *, external: bool = False) -> dict | None:
    if row is None:
        return None
    out = {k: v for k, v in row.items() if k not in _HIDDEN}
    out["missing_layers"] = missing_layers(row)  # a partial analysis (GROBID did not run), ingest.gaps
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
    """Does this project hold the paper already? Only the project's own rows are looked at, so the
    answer says nothing about other projects (no existence oracle)."""
    if sha256:
        ids = papers.own_by_sha256(conn, project_id, sha256.strip().lower())
    else:
        ids = papers.candidate_ids(conn, identifier, project_id)
    for pid in ids:
        if project_paper(conn, project_id, pid) is not None:
            paper = papers.get(conn, pid)
            return {"exists": True, "in_project": True, "paper": {k: paper.get(k) for k in _BRIEF}}
    return {"exists": False, "in_project": False, "paper": None}


# ── add ───────────────────────────────────────────────────────────────────────────────


def link(conn, project_id: str, paper_id: str, *, user_id: str | None, source: str,
         confidential: bool = False, by_agent: bool = False, note: str = "", bibtex_key: str | None = None,
         entry: dict | None = None) -> bool:
    """Hold ``paper_id`` in the project (True if newly linked); BibTeX data of a re-import is refreshed.
    A new link made by an agent token (``by_agent``) is confidential; without a PDF yet it awaits the
    agent's (:func:`settle_awaited_pdf`). An existing link keeps its flag."""
    if source not in SOURCES:
        raise ValueError(f"unknown source {source!r}")
    awaits = by_agent and not _has_pdf(conn, paper_id)
    row = conn.execute(
        """INSERT INTO project_papers (project_id, paper_id, added_by, source, confidential, awaits_agent_pdf,
                                       note, bibtex_key, entry)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (project_id, paper_id) DO UPDATE
           SET bibtex_key = coalesce(EXCLUDED.bibtex_key, project_papers.bibtex_key),
               entry = coalesce(EXCLUDED.entry, project_papers.entry)
           RETURNING (xmax = 0) AS inserted""",
        (str(project_id), str(paper_id), user_id, source, confidential or by_agent, awaits, note or "",
         bibtex_key, Jsonb(entry) if entry is not None else None),
    ).fetchone()
    conn.execute("UPDATE projects SET updated_at = now() WHERE id = %s", (str(project_id),))
    return bool(row["inserted"])


def _has_pdf(conn, paper_id: str) -> bool:
    row = conn.execute("SELECT current_file_id FROM papers WHERE id = %s", (str(paper_id),)).fetchone()
    return bool(row and row["current_file_id"])


def store_paper(conn, project_id: str, raw: str, *, user_id: str | None,
                title: str = "") -> tuple[dict, bool]:
    """The project's own row for ``raw`` (one it holds or held before, so a re-added paper keeps its
    key), else a new row filled by the public metadata lookup. Returns ``(paper, created)``."""
    ident = papers.check_input(raw, title)
    ids = papers.candidate_ids(conn, raw, project_id) + (
        papers.candidate_ids(conn, title, project_id) if title else [])
    ids = list(dict.fromkeys(ids))
    held = [pid for pid in ids if project_paper(conn, project_id, pid)]
    if held or ids:
        return papers.get(conn, (held or ids)[0]), False
    if ident and ident.kind == "sqa":
        raise papers.PaperError(f"unknown internal id: {raw}")
    name = title or ("" if ident else raw)
    return papers.create(conn, project_id=project_id, ident=ident, title=name, user_id=user_id), True


def add(conn, project_id: str, raw: str, *, user_id: str | None, title: str = "",
        source: str = "search", note: str = "", by_agent: bool = False) -> Added:
    """Add a paper by DOI / arXiv id / internal id / title (agent tokens: ``by_agent``, confidential)."""
    paper, created = store_paper(conn, project_id, raw, user_id=user_id, title=title)
    return _hold(conn, project_id, paper, created, user_id=user_id, source=source, note=note,
                 by_agent=by_agent)


def add_by_sha(conn, project_id: str, sha256: str, *, user_id: str | None, by_agent: bool = False,
               uploaded: bool = False) -> Added | None:
    """The project's own paper whose PDF has this hash (a repeated upload); None otherwise. A hash
    alone never links another project's paper: the bytes have to be uploaded. A new link follows the
    upload rule when the bytes were ``uploaded``, else the rule for the adder."""
    for pid in papers.own_by_sha256(conn, project_id, sha256.strip().lower()):
        paper = papers.get(conn, pid)
        return _hold(conn, project_id, paper, False, user_id=user_id, source="upload",
                     confidential=uploaded and starts_confidential(paper), by_agent=by_agent and not uploaded)
    return None


def has_public_identifier(paper: dict) -> bool:
    """A confirmed public identifier: the paper's ``doi`` or ``arxiv_id`` (it was added by it, or the
    project entered it). Identifiers found inside a PDF stay suggestions (``metadata.suggested``, ADR 3
    §2) and never count."""
    return bool(paper.get("doi") or paper.get("arxiv_id"))


def starts_confidential(paper: dict) -> bool:
    """The upload rule. Decision 2026-12-11 (docs/PLAN.md §10): an uploaded PDF without a confirmed public
    identifier (:func:`has_public_identifier`) starts confidential, so an unpublished manuscript is
    never handed whole to agent tokens by default. A member's paper added by identifier starts open, an
    agent token's confidential (2026-12-18, :func:`link`). Members toggle it."""
    return not has_public_identifier(paper)


def _hold(conn, project_id: str, paper: dict, created: bool, *, user_id: str | None, source: str,
          note: str = "", confidential: bool = False, by_agent: bool = False, **bib: Any) -> Added:
    pid = str(paper["id"])
    inserted = link(conn, project_id, pid, user_id=user_id, source=source, note=note,
                    confidential=confidential, by_agent=by_agent, **bib)
    return Added(get_for(conn, project_id, pid), reused=False, created=created, already=not inserted)


# ── upload ────────────────────────────────────────────────────────────────────────────


def upload(conn, project_id: str, data: bytes, *, user_id: str | None, paper_id: str | None = None,
           by_agent: bool = False) -> dict:
    """Add a PDF: with ``paper_id`` it becomes that project paper's PDF; otherwise the same bytes
    uploaded here before give that paper back, else a new confidential row of this project is made
    (identifiers and title found in the file only fill it, as suggestions). Ingest is queued for new
    files; it reuses the analysis of identical bytes (ADR 3 §2). ``by_agent``: an agent token uploads."""
    pdf = papers.store_pdf(data)
    if paper_id:
        return _upload_to(conn, project_id, str(paper_id), pdf, user_id, by_agent)
    again = add_by_sha(conn, project_id, pdf.sha, user_id=user_id, uploaded=True)
    if again is not None:
        return _upload_result(again, duplicate=True)
    found, title = papers.pdf_hints(pdf.path)
    paper = papers.new_for_pdf(conn, project_id, found, title, user_id)
    result = papers.attach_file(conn, str(paper["id"]), pdf, user_id=user_id)
    added = _hold(conn, project_id, result.paper, True, user_id=user_id, source="upload",
                  confidential=starts_confidential(result.paper))
    return _upload_result(added, duplicate=result.duplicate, file_id=result.file_id)


def _upload_to(conn, project_id: str, paper_id: str, pdf: papers.StoredPdf, user_id: str | None,
               by_agent: bool) -> dict:
    """The PDF of a project paper (e.g. a wanted one); the row is the project's own."""
    if project_paper(conn, project_id, paper_id) is None:
        raise papers.PaperError("unknown paper")
    result = papers.attach_file(conn, paper_id, pdf, user_id=user_id)
    settle_awaited_pdf(conn, project_id, paper_id, by_agent=by_agent)
    row = get_for(conn, project_id, paper_id)
    return {**row, "file_id": result.file_id, "duplicate": result.duplicate, "reused": False,
            "created": False}


def _upload_result(added: Added, *, duplicate: bool, file_id: str | None = None) -> dict:
    row = added.row
    current = str(row["current_file_id"]) if row.get("current_file_id") else None
    return {**row, "file_id": file_id or current,
            "duplicate": duplicate, "reused": added.reused, "created": added.created}


def settle_awaited_pdf(conn, project_id: str, paper_id: str, *, by_agent: bool) -> None:
    """The first PDF of a paper an agent token added without one (``awaits_agent_pdf``): uploaded by an
    agent token, the upload rule sets the flag (:func:`starts_confidential`: open with the DOI/arXiv id
    entered when it was added), as if it had come in one step; uploaded by a member it stays confidential
    (often a licensed copy) until a member flips it. Any other paper keeps its flag."""
    row = conn.execute(
        "UPDATE project_papers SET awaits_agent_pdf = false WHERE project_id = %s AND paper_id = %s"
        " AND awaits_agent_pdf RETURNING confidential_locked", (str(project_id), str(paper_id))).fetchone()
    if row is None or not by_agent or row["confidential_locked"]:
        return
    conn.execute("UPDATE project_papers SET confidential = %s WHERE project_id = %s AND paper_id = %s",
                 (starts_confidential(papers.get(conn, paper_id)), str(project_id), str(paper_id)))


# ── change / remove ───────────────────────────────────────────────────────────────────


def update(conn, project_id: str, paper_id: str, fields: dict[str, Any]) -> dict | None:
    """The project note and the bibliographic fields of the project's own row (the flag: set_confidential)."""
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
    conn.execute("UPDATE project_papers SET awaits_agent_pdf = false WHERE project_id = %s AND paper_id = %s",
                 (str(project_id), str(paper_id)))  # a person decided: no agent upload changes it any more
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
