"""Paper rows: register by identifier, search, update, attach PDFs, merge duplicates.

Every row belongs to one project (``papers.project_id``, ADR 3 §2): no write from one project changes
what another sees. People see papers through the project that holds them (``project_papers``,
:mod:`sqa_papers.project_papers`, :mod:`sqa_papers.access.visibility`). Only the analysis of a file is
reused across projects, and only for byte-identical uploads (:mod:`sqa_papers.ingest.handlers`).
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
    "p.metadata, p.current_file_id, p.created_by, p.created_at, p.updated_at, p.project_id"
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


def find_by_alias(conn, alias: str, project_id) -> dict | None:
    """The row of ``project_id`` that carries ``alias`` (aliases are unique per project only)."""
    ids = _alias_ids(conn, alias, project_id)
    return get(conn, ids[0]) if ids else None


def _alias_ids(conn, alias: str, project_id) -> list[str]:
    """Rows carrying ``alias``: of ``project_id``, or of every project when it is None (callers then
    filter by visibility)."""
    scope, params = ("", [alias])
    if project_id is not None:
        scope, params = " AND p.project_id = %s", [alias, str(project_id)]
    return [str(r["paper_id"]) for r in conn.execute(
        "SELECT a.paper_id FROM paper_aliases a JOIN papers p ON p.id = a.paper_id "
        f"WHERE a.alias = %s{scope} ORDER BY p.created_at, p.id", params)]


def candidate_aliases(raw: str) -> list[str]:
    """Aliases to look up for user/agent input: a parsed identifier, else a title alias."""
    ident = identifiers.parse(raw)
    if ident:
        return [ident.ref]
    alias = identifiers.title_alias(raw)
    return [alias] if alias else []


def candidate_ids(conn, raw: str, project_id=None) -> list[str]:
    """Every row ``raw`` may name, best first: the uuid, the alias carriers, then rows carrying the
    same DOI/arXiv id in their columns (older ``sqa:`` rows of a published work). With ``project_id``
    only that project's rows; without, every project's (the caller filters by visibility)."""
    raw = (raw or "").strip()
    scope, extra = ("", []) if project_id is None else (" AND project_id = %s", [str(project_id)])
    if _looks_like_uuid(raw):
        row = conn.execute(f"SELECT 1 FROM papers WHERE id = %s{scope}", [raw, *extra]).fetchone()
        return [raw] if row else []
    out: list[str] = []
    for alias in candidate_aliases(raw):
        out += _alias_ids(conn, alias, project_id)
    ident = identifiers.parse(raw)
    if ident and ident.kind in ("doi", "arxiv"):
        col = "lower(doi)" if ident.kind == "doi" else "arxiv_id"
        value = ident.value.lower() if ident.kind == "doi" else ident.value
        out += [str(r["id"]) for r in conn.execute(
            f"SELECT id FROM papers WHERE {col} = %s{scope} ORDER BY created_at, id", [value, *extra])]
    return list(dict.fromkeys(out))


def own_by_sha256(conn, project_id, sha: str) -> list[str]:
    """Rows of ``project_id`` that have (had) a file with this content hash, current file first."""
    return [str(r["paper_id"]) for r in conn.execute(
        "SELECT DISTINCT ON (f.paper_id) f.paper_id, (p.current_file_id = f.id) AS cur FROM paper_files f "
        "JOIN papers p ON p.id = f.paper_id WHERE f.sha256 = %s AND p.project_id = %s "
        "ORDER BY f.paper_id, cur DESC", (sha, str(project_id))).fetchall()]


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
    conn, *, project_id, ident: Identifier | None, title: str = "", user_id: str | None = None,
    extra: dict | None = None
) -> dict:
    """Insert a new row of ``project_id`` (ref from ``ident`` or a fresh ``sqa:`` id) and queue the
    public metadata lookup. Nothing of another project's row with the same identifier is used."""
    ref = ident.ref if ident and ident.kind in ("doi", "arxiv") else identifiers.new_sqa_ref()
    extra = extra or {}
    row = conn.execute(
        """INSERT INTO papers (project_id, ref, title, doi, arxiv_id, created_by, authors, year, venue,
                               abstract)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (project_id, ref) DO NOTHING RETURNING id""",
        (
            str(project_id),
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
    if row is None:  # a concurrent request of the same project created the same DOI/arXiv paper first
        existing = conn.execute("SELECT id FROM papers WHERE project_id = %s AND ref = %s",
                                (str(project_id), ref)).fetchone()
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


def pdf_hints(path: str) -> tuple[list[Identifier], str]:
    """Identifiers (DOI / arXiv id, placeholders dropped) and a title guess found in an uploaded PDF.

    They are only suggestions for the uploading project's own row: they never bind the upload to an
    existing row and never count as a confirmed public identifier (ADR 3 §2)."""
    found = [i for i in identifiers.find_in_pdf(path) if i.kind in ("doi", "arxiv")]
    return found, identifiers.pdf_title_guess(path)


def new_for_pdf(conn, project_id, found: list[Identifier], title: str, user_id: str | None) -> dict:
    """A new row of ``project_id`` for an uploaded PDF: an ``sqa:`` ref, the title guess, the found
    identifiers kept as suggestions in ``metadata.suggested`` (not in ``doi``/``arxiv_id``)."""
    paper = create(conn, project_id=project_id, ident=None, title=title, user_id=user_id)
    suggested = {i.kind: i.value for i in reversed(found)}
    if suggested:
        conn.execute("UPDATE papers SET metadata = metadata || %s WHERE id = %s",
                     (Jsonb({"suggested": suggested}), paper["id"]))
    return get(conn, paper["id"])


def attach_file(conn, paper_id: str, pdf: StoredPdf, *, user_id: str | None) -> UploadResult:
    """Make ``pdf`` the current file of a paper and queue its analysis (no-op if it already is)."""
    paper = get(conn, paper_id)
    if not paper:
        raise PaperError("unknown paper")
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


def promote(conn, paper_id: str, ident: Identifier) -> None:
    """Give an ``sqa:`` paper its public identifier as ref (DOI preferred over arXiv)."""
    paper = conn.execute("SELECT ref FROM papers WHERE id = %s", (paper_id,)).fetchone()
    col = "doi" if ident.kind == "doi" else "arxiv_id"
    conn.execute(
        f"UPDATE papers SET {col} = coalesce({col}, %s), updated_at = now() WHERE id = %s",
        (ident.value, paper_id),
    )
    better = paper["ref"].startswith("sqa:") or (ident.kind == "doi" and paper["ref"].startswith("arxiv:"))
    taken = conn.execute("SELECT 1 FROM papers WHERE ref = %s AND project_id IS NOT DISTINCT FROM "
                         "(SELECT project_id FROM papers WHERE id = %s)", (ident.ref, paper_id)).fetchone()
    if better and not taken:
        conn.execute("UPDATE papers SET ref = %s WHERE id = %s", (ident.ref, paper_id))


# ── merge ───────────────────────────────────────────────────────────────────────────


def merge(conn, src_id: str, dst_id: str) -> dict | None:
    """Fold paper ``src`` into ``dst`` (same work found twice in one project): aliases, files, the
    project link, bibliography keys and claim evidence. Refused (None) across projects."""
    if str(src_id) == str(dst_id):
        return get(conn, dst_id)
    owners = conn.execute("SELECT count(DISTINCT project_id) AS n, count(project_id) AS k FROM papers "
                          "WHERE id = ANY(%s::uuid[])", ([str(src_id), str(dst_id)],)).fetchone()
    if owners["n"] != 1 or owners["k"] != 2:
        log.info("not merging %s into %s: they belong to different projects", src_id, dst_id)
        return None
    conn.execute("INSERT INTO paper_aliases (alias, paper_id, kind) SELECT alias, %s, kind "
                 "FROM paper_aliases WHERE paper_id = %s ON CONFLICT DO NOTHING", (dst_id, src_id))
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
                                       awaits_agent_pdf, note, bibtex_key, entry)
           SELECT project_id, %s, added_by, added_at, source, confidential, awaits_agent_pdf, note,
                  bibtex_key, entry
             FROM project_papers WHERE paper_id = %s
           ON CONFLICT (project_id, paper_id) DO UPDATE
           SET confidential = project_papers.confidential OR EXCLUDED.confidential,
               awaits_agent_pdf = project_papers.awaits_agent_pdf AND EXCLUDED.awaits_agent_pdf""",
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

    added = project_papers.add(conn, project_id, raw, user_id=user_id, source=source, by_agent=bool(token_id))
    return get(conn, added.row["id"]), added.reused
