"""The hidden shared paper store: register by identifier, search, update, attach PDFs, merge duplicates.

Users never see the store as such: they see papers through the projects that hold them
(``project_papers``, :mod:`sqa_papers.project_papers`, :mod:`sqa_papers.access.visibility`).
All functions take an open psycopg connection (dict rows) so callers control the
transaction; jobs are enqueued inside the same transaction.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from psycopg.types.json import Jsonb

from . import blobs, identifiers, jobs
from .identifiers import Identifier

log = logging.getLogger(__name__)

PAPER_COLUMNS = (
    "p.id, p.ref, p.title, p.authors, p.year, p.venue, p.abstract, p.doi, p.arxiv_id, p.state, "
    "p.metadata, p.current_file_id, p.created_by, p.created_at, p.updated_at"
)
EDITABLE = {"title", "authors", "year", "venue", "abstract"}
STATES = ("registered", "pdf_uploaded", "processing", "ready", "failed")


class PaperError(ValueError):
    """A request about papers that cannot be fulfilled (bad identifier, not a PDF, …)."""


@dataclass
class UploadResult:
    paper: dict
    file_id: str
    created_paper: bool
    duplicate: bool


# ── lookup ──────────────────────────────────────────────────────────────────────────


def get(conn, paper_id: str) -> dict | None:
    row = conn.execute(
        f"""SELECT {PAPER_COLUMNS}, f.page_count, f.version AS file_version, f.status AS file_status
            FROM papers p LEFT JOIN paper_files f ON f.id = p.current_file_id
            WHERE p.id = %s""",
        (paper_id,),
    ).fetchone()
    if row:
        row["aliases"] = [
            r["alias"]
            for r in conn.execute(
                "SELECT alias FROM paper_aliases WHERE paper_id = %s ORDER BY kind, alias", (paper_id,)
            )
        ]
    return row


def find_by_alias(conn, alias: str) -> dict | None:
    row = conn.execute("SELECT paper_id FROM paper_aliases WHERE alias = %s", (alias,)).fetchone()
    return get(conn, row["paper_id"]) if row else None


def candidate_aliases(raw: str) -> list[str]:
    """Aliases to look up for user/agent input: a parsed identifier, else a title alias."""
    ident = identifiers.parse(raw)
    if ident:
        return [ident.ref]
    alias = identifiers.title_alias(raw)
    return [alias] if alias else []


def resolve(conn, raw: str) -> dict | None:
    """Find a paper by any identifier, ref, paper uuid or exact (normalised) title."""
    raw = (raw or "").strip()
    if _looks_like_uuid(raw):
        return get(conn, raw)
    for alias in candidate_aliases(raw):
        paper = find_by_alias(conn, alias)
        if paper:
            return paper
    return None


def candidate_ids(conn, raw: str) -> list[str]:
    """Every store row ``raw`` may name, best first: the uuid, the alias owner, then rows carrying the
    same DOI/arXiv id (a project's own copy of a paper that is confidential elsewhere)."""
    raw = (raw or "").strip()
    if _looks_like_uuid(raw):
        return [raw] if conn.execute("SELECT 1 FROM papers WHERE id = %s", (raw,)).fetchone() else []
    out: list[str] = []
    for alias in candidate_aliases(raw):
        row = conn.execute("SELECT paper_id FROM paper_aliases WHERE alias = %s", (alias,)).fetchone()
        if row:
            out.append(str(row["paper_id"]))
    ident = identifiers.parse(raw)
    if ident and ident.kind in ("doi", "arxiv"):
        col = "lower(doi)" if ident.kind == "doi" else "arxiv_id"
        value = ident.value.lower() if ident.kind == "doi" else ident.value
        out += [str(r["id"]) for r in conn.execute(
            f"SELECT id FROM papers WHERE {col} = %s ORDER BY created_at, id", (value,))]
    return list(dict.fromkeys(out))


def by_sha256(conn, sha: str) -> list[str]:
    """Papers that have (had) a file with this content hash, current file first."""
    return [str(r["paper_id"]) for r in conn.execute(
        "SELECT DISTINCT ON (f.paper_id) f.paper_id, (p.current_file_id = f.id) AS cur FROM paper_files f "
        "JOIN papers p ON p.id = f.paper_id WHERE f.sha256 = %s ORDER BY f.paper_id, cur DESC",
        (sha,)).fetchall()]


def _looks_like_uuid(value: str) -> bool:
    import uuid

    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def list_papers(
    conn,
    *,
    q: str = "",
    state: str = "",
    within: tuple[str, list] | None = None,
    has_pdf: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """Page of papers (newest first, or by relevance when ``q`` is given) plus the total count.

    ``within`` = ``(sql, params)`` of a SELECT of ``paper_id`` limiting the result (visibility)."""
    where, params = ["true"], []
    if q.strip():
        where.append(
            "(p.search_tsv @@ websearch_to_tsquery('english', %s) OR p.title ILIKE %s "
            "OR p.ref ILIKE %s OR p.authors::text ILIKE %s)"
        )
        like = f"%{q.strip()}%"
        params += [q, like, like, like]
    if state:
        where.append("p.state = %s")
        params.append(state)
    if within is not None:
        where.append(f"p.id IN ({within[0]})")
        params += list(within[1])
    if has_pdf is not None:
        where.append("p.current_file_id IS NOT NULL" if has_pdf else "p.current_file_id IS NULL")
    clause = " AND ".join(where)
    order = "p.updated_at DESC"
    order_params: list[Any] = []
    if q.strip():
        order = "ts_rank(p.search_tsv, websearch_to_tsquery('english', %s)) DESC, p.updated_at DESC"
        order_params = [q]
    total = conn.execute(f"SELECT count(*) AS n FROM papers p WHERE {clause}", params).fetchone()["n"]
    rows = conn.execute(
        f"""SELECT {PAPER_COLUMNS}, f.page_count, f.version AS file_version
            FROM papers p LEFT JOIN paper_files f ON f.id = p.current_file_id
            WHERE {clause} ORDER BY {order} LIMIT %s OFFSET %s""",
        [*params, *order_params, max(1, min(limit, 500)), max(0, offset)],
    ).fetchall()
    return {"items": rows, "total": total}


# ── create / update ─────────────────────────────────────────────────────────────────


def add_aliases(conn, paper_id: str, aliases: list[tuple[str, str]]) -> None:
    """Attach aliases ``(alias, kind)``; an alias already owned by another paper is kept there."""
    for alias, kind in aliases:
        conn.execute(
            "INSERT INTO paper_aliases (alias, paper_id, kind) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
            (alias, paper_id, kind),
        )


def _aliases_for(ident: Identifier | None, title: str) -> list[tuple[str, str]]:
    out = [(ident.ref, ident.kind)] if ident else []
    t = identifiers.title_alias(title)
    if t:
        out.append((t, "title"))
    return out


def create(
    conn, *, ident: Identifier | None, title: str = "", user_id: str | None = None, extra: dict | None = None
) -> dict:
    """Insert a new paper (ref from ``ident`` or a fresh ``sqa:`` id) and queue metadata resolution."""
    ref = ident.ref if ident and ident.kind in ("doi", "arxiv") else identifiers.new_sqa_ref()
    extra = extra or {}
    row = conn.execute(
        """INSERT INTO papers (ref, title, doi, arxiv_id, created_by, authors, year, venue, abstract)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (ref) DO NOTHING RETURNING id""",
        (
            ref,
            title or "",
            ident.value if ident and ident.kind == "doi" else None,
            ident.value if ident and ident.kind == "arxiv" else None,
            user_id,
            Jsonb(extra.get("authors") or []),
            extra.get("year"),
            extra.get("venue"),
            extra.get("abstract"),
        ),
    ).fetchone()
    if row is None:  # a concurrent request created the same DOI/arXiv paper first
        existing = conn.execute("SELECT id FROM papers WHERE ref = %s", (ref,)).fetchone()
        return get(conn, str(existing["id"]))
    paper_id = str(row["id"])
    add_aliases(conn, paper_id, [(ref, ref.split(":", 1)[0])] + _aliases_for(ident, title))
    if ident and ident.kind in ("doi", "arxiv"):
        jobs.enqueue("resolve_metadata", {"paper_id": paper_id}, conn=conn)
    return get(conn, paper_id)


def check_input(raw: str, title: str = "") -> Identifier | None:
    """The identifier in ``raw`` (None for a title); ``PaperError`` if it is neither."""
    ident = identifiers.parse(raw)
    if not ident and not (title or identifiers.title_alias(raw)):
        raise PaperError(f"not a DOI, arXiv id or usable title: {raw!r}")
    return ident


def register(conn, raw: str, *, user_id: str | None, title: str = "", **_legacy) -> tuple[dict, bool]:
    """Find or create a store paper for ``raw`` (identifier or title). Returns ``(paper, created)``.

    Store level only: it neither checks nor grants visibility. Projects add papers through
    :func:`sqa_papers.project_papers.add` (which keeps confidential papers of other projects out).
    ``_legacy`` swallows the old ``note``/``token_id``/``request_pdf`` arguments (no Wanted inbox)."""
    ident = check_input(raw, title)
    if ident and ident.kind == "sqa":
        paper = find_by_alias(conn, ident.ref)
        if not paper:
            raise PaperError(f"unknown internal id: {raw}")
        return paper, False
    paper = resolve(conn, raw) or (resolve(conn, title) if title else None)
    if paper is not None:
        return paper, False
    return create(conn, ident=ident, title=title or ("" if ident else raw), user_id=user_id), True


def create_copy(conn, *, ident: Identifier | None, title: str = "", user_id: str | None = None) -> dict:
    """A separate store row for a work whose existing row may not be shared (confidential elsewhere).

    It gets a fresh ``sqa:`` ref (refs and aliases stay with the original), carries the DOI/arXiv id
    in its columns so lookups find it, copies nothing else and resolves its metadata itself."""
    paper = create(conn, ident=None, title=title, user_id=user_id)
    if ident and ident.kind in ("doi", "arxiv"):
        col = "doi" if ident.kind == "doi" else "arxiv_id"
        conn.execute(f"UPDATE papers SET {col} = %s WHERE id = %s", (ident.value, paper["id"]))
        jobs.enqueue("resolve_metadata", {"paper_id": str(paper["id"])}, conn=conn)
    return get(conn, paper["id"])


_BIBLIOGRAPHIC = ("title", "authors", "year", "venue", "abstract", "doi", "arxiv_id")


def update(conn, paper_id: str, fields: dict[str, Any]) -> dict | None:
    """Update editable fields; a new title also gets a ``title:`` alias."""
    changes = {k: v for k, v in fields.items() if k in EDITABLE}
    if not changes:
        return get(conn, paper_id)
    sets = ", ".join(f"{k} = %s" for k in changes)
    values = [Jsonb(v) if k == "authors" else v for k, v in changes.items()]
    conn.execute(f"UPDATE papers SET {sets}, updated_at = now() WHERE id = %s", [*values, paper_id])
    typed = {k: "user" for k in changes if k in _BIBLIOGRAPHIC}
    if typed:  # provenance: what a user typed is never overwritten by lookups
        conn.execute(
            """UPDATE papers SET metadata = jsonb_set(coalesce(metadata, '{}'::jsonb), '{sources}',
                 coalesce(metadata->'sources', '{}'::jsonb) || %s::jsonb) WHERE id = %s""",
            (Jsonb(typed), paper_id),
        )
    if "title" in changes:
        add_aliases(conn, paper_id, _aliases_for(None, changes["title"]))
    return get(conn, paper_id)


def set_state(conn, paper_id: str, state: str) -> None:
    if state not in STATES:
        raise ValueError(state)
    conn.execute("UPDATE papers SET state = %s, updated_at = now() WHERE id = %s", (state, paper_id))


# ── upload ──────────────────────────────────────────────────────────────────────────


def is_pdf(data: bytes) -> bool:
    return data[:1024].lstrip().startswith(b"%PDF-")


@dataclass
class StoredPdf:
    sha: str
    size: int
    path: str


def store_pdf(data: bytes) -> StoredPdf:
    """Put the bytes into the blob store (content-addressed); ``PaperError`` unless it is a PDF."""
    if not is_pdf(data):
        raise PaperError("only PDF files are accepted")
    sha = blobs.put(data)
    return StoredPdf(sha, len(data), str(blobs.path_for(sha)))


def match_pdf(conn, path: str) -> tuple[list[str], list[Identifier], str]:
    """Store rows an uploaded PDF may belong to (identifiers in the file, else its title), the
    identifiers found and the title guess."""
    found = identifiers.find_in_pdf(path)
    ids: list[str] = []
    for ident in found:
        ids += candidate_ids(conn, ident.ref)
    title = identifiers.pdf_title_guess(path)
    if not ids and title:
        ids = candidate_ids(conn, title)
    return list(dict.fromkeys(ids)), found, title


def new_for_pdf(conn, found: list[Identifier], title: str, user_id: str | None, *, copy: bool) -> dict:
    """A store row for an uploaded PDF nobody has yet (``copy``: the work exists but may not be shared)."""
    ident = next((i for i in found if i.kind in ("doi", "arxiv")), None)
    if copy:
        return create_copy(conn, ident=ident, title=title, user_id=user_id)
    return create(conn, ident=ident, title=title, user_id=user_id)


def attach_file(conn, paper_id: str, pdf: StoredPdf, *, user_id: str | None,
                found: list[Identifier] = ()) -> UploadResult:
    """Make ``pdf`` the current file of a paper and queue its analysis (no-op if it already is)."""
    paper = get(conn, paper_id)
    if not paper:
        raise PaperError("unknown paper")
    _adopt_identifiers(conn, paper, list(found))
    if paper["current_file_id"]:
        current = conn.execute("SELECT id FROM paper_files WHERE id = %s AND sha256 = %s",
                               (paper["current_file_id"], pdf.sha)).fetchone()
        if current:
            return UploadResult(get(conn, paper_id), str(current["id"]), False, True)
    file_id = _add_file(conn, paper_id, pdf.sha, pdf.size, identifiers.page_count(pdf.path), user_id)
    return UploadResult(get(conn, paper_id), file_id, False, False)


def _add_file(conn, paper_id: str, sha: str, size: int, pages: int, user_id: str | None) -> str:
    version = conn.execute(
        "SELECT coalesce(max(version), 0) + 1 AS v FROM paper_files WHERE paper_id = %s", (paper_id,)
    ).fetchone()["v"]
    file_id = str(
        conn.execute(
            """INSERT INTO paper_files (paper_id, sha256, size, page_count, version, uploaded_by)
           VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
            (paper_id, sha, size, pages, version, user_id),
        ).fetchone()["id"]
    )
    conn.execute(
        "UPDATE papers SET current_file_id = %s, state = 'pdf_uploaded', updated_at = now() WHERE id = %s",
        (file_id, paper_id),
    )
    jobs.enqueue("ingest_file", {"file_id": file_id, "paper_id": paper_id}, conn=conn)
    return file_id


def _adopt_identifiers(conn, paper: dict, found: list[Identifier]) -> None:
    """Identifiers discovered in a PDF become aliases; an ``sqa:`` paper is promoted to its DOI."""
    for ident in found:
        if ident.kind not in ("doi", "arxiv"):
            continue
        owner = find_by_alias(conn, ident.ref)
        if owner and str(owner["id"]) != str(paper["id"]):
            continue
        add_aliases(conn, paper["id"], [(ident.ref, ident.kind)])
        promote(conn, paper["id"], ident)


def promote(conn, paper_id: str, ident: Identifier) -> None:
    """Give an ``sqa:`` paper its public identifier as ref (DOI preferred over arXiv)."""
    paper = conn.execute("SELECT ref, doi, arxiv_id FROM papers WHERE id = %s", (paper_id,)).fetchone()
    col = "doi" if ident.kind == "doi" else "arxiv_id"
    conn.execute(
        f"UPDATE papers SET {col} = coalesce({col}, %s), updated_at = now() WHERE id = %s",
        (ident.value, paper_id),
    )
    better = paper["ref"].startswith("sqa:") or (ident.kind == "doi" and paper["ref"].startswith("arxiv:"))
    taken = conn.execute("SELECT 1 FROM papers WHERE ref = %s", (ident.ref,)).fetchone()
    if better and not taken:
        conn.execute("UPDATE papers SET ref = %s WHERE id = %s", (ident.ref, paper_id))


# ── merge ───────────────────────────────────────────────────────────────────────────


def merge(conn, src_id: str, dst_id: str) -> dict | None:
    """Fold paper ``src`` into ``dst`` (same work found twice): aliases, files, project links,
    bibliography keys and claim evidence. Refused (None) when it would share a file that is held
    confidentially only (:func:`sqa_papers.access.visibility.merge_allowed`)."""
    from .access.visibility import merge_allowed

    if str(src_id) == str(dst_id):
        return get(conn, dst_id)
    if not merge_allowed(conn, src_id, dst_id):
        log.info("not merging %s into %s: a confidential file would be shared", src_id, dst_id)
        return None
    conn.execute("UPDATE paper_aliases SET paper_id = %s WHERE paper_id = %s", (dst_id, src_id))
    _move_links(conn, src_id, dst_id)
    src = conn.execute("SELECT current_file_id FROM papers WHERE id = %s", (src_id,)).fetchone()
    dst = conn.execute("SELECT current_file_id FROM papers WHERE id = %s", (dst_id,)).fetchone()
    if src and src["current_file_id"] and dst and not dst["current_file_id"]:
        conn.execute(
            "UPDATE paper_files SET paper_id = %s, version = version + 1000 WHERE paper_id = %s",
            (dst_id, src_id),
        )
        conn.execute(
            "UPDATE papers SET current_file_id = %s, state = (SELECT state FROM papers WHERE id = %s) "
            "WHERE id = %s",
            (src["current_file_id"], src_id, dst_id),
        )
    conn.execute("DELETE FROM papers WHERE id = %s", (src_id,))
    return get(conn, dst_id)


def _move_links(conn, src_id: str, dst_id: str) -> None:
    """Project links, keys and evidence of ``src`` follow it to ``dst`` (dst's own rows win)."""
    conn.execute(
        """INSERT INTO project_papers (project_id, paper_id, added_by, added_at, source, confidential,
                                       note, bibtex_key, entry)
           SELECT project_id, %s, added_by, added_at, source, confidential, note, bibtex_key, entry
             FROM project_papers WHERE paper_id = %s
           ON CONFLICT (project_id, paper_id) DO UPDATE
           SET confidential = project_papers.confidential OR EXCLUDED.confidential""",
        (dst_id, src_id),
    )
    conn.execute("UPDATE project_bib_keys SET paper_id = %s WHERE paper_id = %s", (dst_id, src_id))
    conn.execute(
        """UPDATE claim_evidence e SET paper_id = %s WHERE e.paper_id = %s AND NOT EXISTS (
             SELECT 1 FROM claim_evidence d WHERE d.claim_id = e.claim_id AND d.paper_id = %s
             AND d.item_key = e.item_key)""",
        (dst_id, src_id, dst_id),
    )


def add_to_project(conn, project_id: str, raw: str, *, user_id: str | None, source: str = "search",
                   token_id: str | None = None) -> tuple[dict, bool]:
    """Register-or-link ``raw`` into a project (hook for ``writing.related``): ``(paper, reused)``.

    Delegates to :func:`sqa_papers.project_papers.add`; raises ``PaperError`` for unusable input."""
    from . import project_papers

    added = project_papers.add(conn, project_id, raw, user_id=user_id, source=source)
    return get(conn, added.row["id"]), added.reused
