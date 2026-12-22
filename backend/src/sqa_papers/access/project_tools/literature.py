"""The token's literature (``project_papers``) beyond ``register_paper``: list with state, keys and the
confidential flag, upload a paper's PDF, import BibTeX, notes, removal. Changes need the ``register``
scope and the editor role. Tokens see confidential project papers (decision 2026-12-11) but
never flip that flag; an uploaded PDF without a public identifier starts confidential
(``project_papers.starts_confidential``), and so does a paper a token adds without uploading its PDF
(2026-12-18, ``project_papers.settle_awaited_pdf``)."""

from __future__ import annotations

from ... import bibtex, papers, project_papers
from ..common import AccessError, Viewer, jsonable
from ..resolve import get_paper, state_hint
from ..visibility import is_guest, is_token
from . import limits
from .common import Result, decode_b64, project, result, tool

_FIELDS = ("ref", "title", "authors", "year", "venue", "doi", "arxiv_id", "state", "wanted", "key",
           "note", "source", "confidential", "claim_count", "added_at", "page_count", "file_version",
           "missing_layers")


def _row(row: dict) -> dict:
    out = {k: row.get(k) for k in _FIELDS}
    out["paper_id"] = row["id"]
    out["authors"] = [a.get("name") for a in (row.get("authors") or []) if isinstance(a, dict)][:12]
    return out


def _regenerate(conn, project_id: str) -> None:
    from ...writing import refs

    refs.regenerate(conn, project_id)


@tool("list_project_papers", "read",
      "The project's literature with state (ready, processing, registered = PDF missing, failed), "
      "BibTeX key, note, claim count, `confidential` (confidential: capped excerpts only; others can be "
      "read whole with get_paper_text / get_paper_pdf) and `missing_layers` (a ready paper analysed without "
      "GROBID: no sections, references, citations); `state` filters (or 'wanted'), `q` searches.")
def list_project_papers(conn, viewer: Viewer, state: str = "", q: str = "") -> Result:
    _row_, who = project(conn, viewer, manuscript=False)
    rows = project_papers.list_for(conn, who.project_id, external=is_guest(viewer),
                                   state=str(state or ""), q=str(q or ""))
    return result(who, {"papers": jsonable([_row(r) for r in rows])})


def _visible(conn, viewer: Viewer, who, paper_id) -> dict | None:
    row = project_papers.get_for(conn, who.project_id, str(paper_id), external=is_guest(viewer))
    return _row(row) if row else None


@tool("upload_paper_pdf", "register",
      "Upload a paper's PDF as base64 (at most 25 MB): with `paper` it becomes that project paper's PDF "
      "(e.g. one you registered without PDF: it then opens if it has its DOI/arXiv id), else the same "
      "bytes give their paper back or a new confidential paper is added (identifiers in the file are only "
      "suggestions). Analysis runs in the background; poll paper_status.")
def upload_paper_pdf(conn, viewer: Viewer, content_base64: str, paper: str | None = None) -> Result:
    _row_, who = project(conn, viewer, "editor", manuscript=False)
    data = decode_b64(content_base64)
    if viewer.external:
        limits.check_uploads(conn, viewer.user_id, logged_already=False)
    target = str(get_paper(conn, viewer, paper)["id"]) if paper else None
    try:
        out = project_papers.upload(conn, who.project_id, data, user_id=viewer.user_id, paper_id=target,
                                    by_agent=is_token(viewer))
    except papers.PaperError as exc:
        raise AccessError(str(exc), "invalid", 415 if "PDF" in str(exc) else 404) from exc
    _regenerate(conn, who.project_id)
    shown = _visible(conn, viewer, who, out["id"])
    data_out = {"paper": shown, "duplicate": out.get("duplicate"), "reused": out.get("reused"),
                "hint": state_hint(shown["state"]) if shown else "The PDF was added."}
    return result(who, data_out)


@tool("import_bibtex", "register",
      "Import BibTeX entries into the project's literature: matched papers are linked (keeping the "
      "entry's key), new ones registered without PDF and confidential until you upload their PDF; "
      "ambiguous entries and those that are no paper (websites, software) are skipped. Counts, "
      "`skipped_keys` and `problems` (entries that could not be read, duplicates).")
def import_bibtex(conn, viewer: Viewer, text: str) -> Result:
    _row_, who = project(conn, viewer, "editor", manuscript=False)
    if len(str(text or "").encode("utf-8", "ignore")) > bibtex.MAX_BIBTEX_BYTES:
        raise AccessError("BibTeX text is too large", "too_large", 413)
    try:
        counts = bibtex.commit(conn, who.project_id, str(text or ""), user_id=viewer.user_id,
                               by_agent=is_token(viewer))
    except bibtex.BibtexError as exc:
        raise AccessError(str(exc), "invalid", 422) from exc
    _regenerate(conn, who.project_id)
    return result(who, counts)


@tool("move_bib_to_literature", "projects:write",
      "Move the papers of a user .bib file into the literature (sqa-refs.bib) under the keys the text cites. "
      "Without `confirm` nothing changes: you get the entries, problems and `asks` (whether sqa-refs must be "
      "added to the documents in `loads`). With confirm=true the papers are imported; they leave the .bib "
      "only if the documents load sqa-refs already or add_to_bibliography=true lets the tool add it. Ask "
      "your user before that. `keys` limits the entries (default: every paper; websites etc. stay).")
def move_bib_to_literature(conn, viewer: Viewer, path: str, confirm: bool = False,
                           add_to_bibliography: bool = False, keys: list[str] | None = None) -> Result:
    from ...writing import bib_move
    from ...writing import project as wp

    _row_, who = project(conn, viewer, "editor")
    file_id = str(wp.text_file(conn, who.project_id, path=path)["id"])
    if not confirm:
        return result(who, bib_move.plan(conn, who, file_id))
    return result(who, bib_move.move(conn, who, file_id, keys=keys,
                                     add_to_bibliography=bool(add_to_bibliography)))


@tool("set_paper_note", "register", "Set the project's note on one of its papers (replaces it; '' clears).")
def set_paper_note(conn, viewer: Viewer, paper: str, note: str) -> Result:
    _row_, who = project(conn, viewer, "editor", manuscript=False)
    if len(str(note or "")) > 5000:
        raise AccessError("note is longer than 5000 characters", "too_large", 413)
    pid = str(get_paper(conn, viewer, paper)["id"])
    project_papers.update(conn, who.project_id, pid, {"note": str(note or "")})
    return result(who, {"paper": _visible(conn, viewer, who, pid)})


@tool("remove_project_paper", "register",
      "Remove a paper from the project's literature (its BibTeX key stays reserved; claims keep evidence).")
def remove_project_paper(conn, viewer: Viewer, paper: str) -> Result:
    _row_, who = project(conn, viewer, "editor", manuscript=False)
    row = get_paper(conn, viewer, paper)
    project_papers.remove(conn, who.project_id, str(row["id"]))
    _regenerate(conn, who.project_id)
    return result(who, {"removed": row["ref"], "paper_id": row["id"]})


@tool("list_unresolved_citations", "projects:read",
      "\\cite keys of the .tex files that no .bib file defines, each with its sites (path, line); fix one "
      "with assign_citation_key.")
def list_unresolved_citations(conn, viewer: Viewer) -> Result:
    from ...writing import refs

    _row_, who = project(conn, viewer)
    return result(who, {"unresolved": refs.unresolved(conn, who.project_id)})


@tool("assign_citation_key", "projects:write",
      "The references quick fix: give a paper (a project paper, or a DOI/arXiv id that is added to the "
      "literature) its BibTeX key in sqa-refs.bib; `key` asks for exactly that key (e.g. an unresolved "
      "\\cite), else the paper keeps or gets its managed key.")
def assign_citation_key(conn, viewer: Viewer, paper: str, key: str | None = None) -> Result:
    from ...writing import refs

    _row_, who = project(conn, viewer, "editor")
    try:
        paper_id, identifier = str(get_paper(conn, viewer, paper)["id"]), None
    except AccessError:
        paper_id, identifier = None, paper
    out = refs.add(conn, who.project_id, user_id=viewer.user_id, paper_id=paper_id, identifier=identifier,
                   key=key, by_agent=is_token(viewer))
    return result(who, out)
