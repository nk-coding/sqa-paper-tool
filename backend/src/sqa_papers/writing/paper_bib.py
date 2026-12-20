"""One project paper's BibTeX entry (the paper's "BibTeX" dialog, REST and the agent tools).

- The entry shown is exactly the paper's block in ``sqa-refs.bib``: the project's stored entry
  (``project_papers.entry``: imported or edited here) or, without one, generated from the paper's
  metadata. Saving stores type + fields on ``project_papers`` (this project only; other projects
  holding the same paper keep theirs); an entry equal to the generated one is not stored, so it
  keeps following the metadata. Reset drops the stored entry.
- The entry's key is the paper's managed key. Changing it is allowed only to a free key (no other
  ``project_bib_keys`` row, no entry of any .bib file); a key some ``\\cite`` uses changes only with
  ``rename_citations``, which rewrites those keys in every .tex file (one checked edit per file
  through the live documents, so open editors follow). The saved key is pinned (a placeholder key
  an editor kept is no longer re-derived).
- A paper cited through an entry of a user .bib file is shown from that file, read-only.
- Viewers read, editors write (tokens with ``projects:write``, never share-link guests). Entries are
  metadata, not paper content: agent tokens read and edit confidential papers' entries too
  (decision 2026-12-11); share-link guests never reach confidential papers.
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

from .. import bibtex
from ..access.common import AccessError, jsonable
from . import _ext, latex, refs, related
from . import project as P
from .project import Who


def _require_visible(conn, who: Who, paper_id: str) -> None:
    if not related.holds(conn, who.project_id, paper_id, external=who.hides_confidential):
        raise AccessError("No such paper in this project.", "not_found", 404)


def _user_key(conn, project_id: str, paper_id: str) -> dict | None:
    return conn.execute(
        "SELECT key, bib_path FROM project_bib_keys WHERE project_id = %s AND paper_id = %s "
        "AND source = 'user' ORDER BY created_at, key LIMIT 1", (str(project_id), str(paper_id))).fetchone()


def _row_and_key(conn, project_id: str, paper_id: str) -> tuple[dict, str]:
    row = refs.paper_row(conn, project_id, paper_id)
    if row is None:
        raise AccessError("No such paper in this project.", "not_found", 404)
    return row, refs.assign_keys(conn, project_id, [row])[str(paper_id)]


def _managed_view(conn, project_id: str, paper_id: str) -> dict:
    row, key = _row_and_key(conn, project_id, paper_id)
    stored = bool((row.get("entry") or {}).get("fields"))
    return {"paper_id": str(paper_id), "mode": "managed", "key": key,
            "text": bibtex.serialize([refs.entry_of(row, key)]), "overridden": stored,
            "cited": key in refs.cited_keys(conn, project_id), "bib_path": refs.BIB_PATH, "line": None}


def _user_view(conn, project_id: str, paper_id: str, user: dict) -> dict:
    row = P.file_by_path(conn, project_id, user["bib_path"]) if user["bib_path"] else None
    found = bibtex.locate(P.read_text(conn, row["id"]), user["key"]) if row else None
    return {"paper_id": str(paper_id), "mode": "user", "key": user["key"],
            "text": (found[0] + "\n") if found else "", "overridden": False,
            "cited": user["key"] in refs.cited_keys(conn, project_id), "bib_path": user["bib_path"],
            "line": found[1] if found else None}


def get(conn, who: Who, paper_id: str) -> dict:
    """The paper's entry as ``{mode: managed|user, key, text, overridden, cited, bib_path, line}``."""
    _require_visible(conn, who, paper_id)
    refs._lock(conn, who.project_id)
    refs.sync_user_bibs(conn, who.project_id)
    user = _user_key(conn, who.project_id, paper_id)
    view = _user_view(conn, who.project_id, paper_id, user) if user else _managed_view(
        conn, who.project_id, paper_id)
    return jsonable(view)


def _writable(conn, who: Who, paper_id: str) -> None:
    who.require("editor")
    if who.hides_confidential:  # like every paper change: never share-link visitors
        raise AccessError("Share-link guests cannot change papers.", "forbidden", 403)
    _require_visible(conn, who, paper_id)
    refs._lock(conn, who.project_id)
    refs.sync_user_bibs(conn, who.project_id)
    user = _user_key(conn, who.project_id, paper_id)
    if user is not None:
        raise _defined_in_user_bib(_user_view(conn, who.project_id, paper_id, user))


def _defined_in_user_bib(view: dict) -> AccessError:
    """409 naming the user .bib file and line that define the paper's key, with the two ways out."""
    key, path = view["key"], view["bib_path"]
    where = f"{path}, line {view['line']}" if view["line"] else path
    return AccessError(
        f"This paper is cited as {key!r} through the entry in {where} (a user .bib file), so its entry is "
        f"edited there, not here. Either edit that entry in {path}, or delete it from {path} and then set "
        f"this entry again with the key {key!r}, so every \\cite{{{key}}} keeps resolving.",
        "defined_in_user_bib", 409)


def _parse(text: str) -> bibtex.BibEntry:
    try:
        return bibtex.parse_one(text or "")
    except bibtex.BibtexError as exc:
        raise AccessError(str(exc), "invalid_bibtex", 422) from exc


def _store(conn, project_id: str, paper_id: str, entry: bibtex.BibEntry | None) -> None:
    stored = {"type": entry.type, "fields": entry.fields, "order": list(entry.fields)} if entry else None
    value = Jsonb(stored) if stored else None
    conn.execute("UPDATE project_papers SET entry = %s WHERE project_id = %s AND paper_id = %s",
                 (value, str(project_id), str(paper_id)))


def save(conn, who: Who, paper_id: str, text: str, *, rename_citations: bool = False) -> dict:
    """Store the edited entry (exactly one, see :func:`bibtex.parse_one`); a new key per the module rules.
    Returns the new view plus ``renamed_in`` (paths whose ``\\cite`` keys were rewritten)."""
    _writable(conn, who, paper_id)
    entry = _parse(text)
    row, key = _row_and_key(conn, who.project_id, paper_id)
    renamed: list[str] = []
    if entry.key != key:
        renamed = change_key(conn, who, key, entry.key, rename_citations=rename_citations)
    else:  # an editor saw and kept it: no longer re-derived like a placeholder
        conn.execute("UPDATE project_bib_keys SET pinned = true WHERE project_id = %s AND key = %s",
                     (str(who.project_id), key))
    generated = refs.generated_entry(row, entry.key)
    same = (generated.type, generated.fields) == (entry.type, entry.fields)
    _store(conn, who.project_id, paper_id, None if same else entry)
    refs.regenerate(conn, who.project_id)
    return jsonable({**_managed_view(conn, who.project_id, paper_id), "renamed_in": renamed})


def reset(conn, who: Who, paper_id: str) -> dict:
    """Drop the project's stored entry: the paper's entry is generated from its metadata again (same key)."""
    _writable(conn, who, paper_id)
    _store(conn, who.project_id, paper_id, None)
    refs.regenerate(conn, who.project_id)
    return jsonable(_managed_view(conn, who.project_id, paper_id))


def _key_taken(conn, project_id: str, key: str) -> bool:
    row = conn.execute("SELECT 1 FROM project_bib_keys WHERE project_id = %s AND key = %s",
                       (str(project_id), key)).fetchone()
    return row is not None or key in refs.known_keys(conn, project_id)


def _cite_sites(conn, project_id: str, key: str) -> list[tuple[dict, list[tuple[int, int]]]]:
    """.tex files citing ``key`` with the spans of the key in their cites."""
    out = []
    for row in P.tex_files(conn, project_id):
        spans = latex.cite_key_spans(P.read_text(conn, row["id"]), key)
        if spans:
            out.append((row, spans))
    return out


def change_key(conn, who: Who, old: str, new: str, *, rename_citations: bool) -> list[str]:
    """Make ``new`` the managed key instead of ``old`` (pinned); with ``rename_citations`` every
    ``\\cite`` of ``old`` follows. Returns the paths of the rewritten .tex files."""
    if not bibtex.KEY_RE.match(new):
        raise AccessError(f"{new!r} is not a usable citation key.", "invalid", 422)
    if _key_taken(conn, who.project_id, new):
        raise AccessError(f"The key {new!r} is already used by another reference.", "key_taken", 409)
    sites = _cite_sites(conn, who.project_id, old)
    if sites and not rename_citations:
        paths = ", ".join(row["path"] for row, _ in sites)
        raise AccessError(f"The key {old!r} is cited in {paths}. Rename the citations too, or keep the key.",
                          "key_cited", 409)
    for row, spans in sites:
        P.require_writable(row)
        try:
            _ext.ydocs().apply_edits(conn, str(row["id"]), [(s, e, new) for s, e in spans], who.actor(),
                                     expect={s: old for s, _ in spans})
        except ValueError as exc:
            raise AccessError(f"{row['path']} changed meanwhile; try again.", "conflict", 409) from exc
    conn.execute("UPDATE project_bib_keys SET key = %s, pinned = true WHERE project_id = %s AND key = %s "
                 "AND source = 'managed'", (new, str(who.project_id), old))
    conn.execute("UPDATE claims SET cite_keys = array_replace(cite_keys, %s, %s) "
                 "WHERE project_id = %s AND %s = ANY(cite_keys)", (old, new, str(who.project_id), old))
    return [row["path"] for row, _ in sites]
