"""*Move to Literature*: the papers of a user .bib file become project papers (``sqa-refs.bib``).

Moving means: import the chosen entries under **the keys the text already cites**, take them out of the
.bib, and load ``sqa-refs`` where the file is loaded. What is not a paper (websites, software, whole
proceedings) stays in the file, and so does every entry whose move would change what a ``\\cite``
resolves to (``KEEP``).

Loading ``sqa-refs`` edits the author's own document, so it happens only when the caller says so
(``add_to_bibliography``): :func:`plan` tells whether it is needed (``asks``). Without it the papers are
only copied into Literature and the .bib keeps every entry, since the document still reads them there.
The same holds for a .bib no document loads. Everything is one transaction.
"""

from __future__ import annotations

import posixpath
import re

from .. import bibtex
from ..access.common import AccessError, jsonable
from . import _ext, latex, refs
from . import project as P
from .project import Who

MANAGED = refs.BIB_PATH.removesuffix(".bib")
# Why a chosen entry stays in the file.
KEEP = ("duplicate_key", "crossref_parent", "unusable_key", "key_taken", "cited_under_other_key", "no_match")
_LOADS = re.compile(r"\\(bibliography|addbibresource)\s*(?:\[[^\]\n]*\]\s*)?\{([^{}]*)\}")


# ── where a .bib file is loaded ──────────────────────────────────────────────────────


def _names(value: str) -> list[str]:
    return [n.strip() for n in value.split(",") if n.strip()]


def _is_file(name: str, tex_path: str, bib_path: str) -> bool:
    """Whether a loaded ``name`` means ``bib_path`` (relative to the project root or to the .tex file)."""
    name = name if name.lower().endswith(".bib") else f"{name}.bib"
    return bib_path in (posixpath.normpath(name),
                        posixpath.normpath(posixpath.join(posixpath.dirname(tex_path), name)))


def _commands(text: str) -> list[dict]:
    return [{"command": m.group(1), "names": _names(m.group(2)), "start": m.start(),
             "inner": m.span(2)} for m in _LOADS.finditer(latex.mask_comments(text))]


def _loads(conn, project_id: str, bib_path: str) -> list[dict]:
    """The commands loading ``bib_path``: ``{file, text, path, line, command, names, start, inner,
    managed}``; ``managed`` = the same .tex file loads sqa-refs.bib too."""
    out = []
    for row in P.tex_files(conn, project_id):
        text = P.read_text(conn, row["id"])
        commands = _commands(text)
        managed = any(_is_file(n, row["path"], refs.BIB_PATH) for c in commands for n in c["names"])
        out += [{**c, "file": row, "text": text, "path": row["path"], "managed": managed,
                 "line": latex.line_of(text, c["start"])}
                for c in commands if any(_is_file(n, row["path"], bib_path) for n in c["names"])]
    return out


def _edited_command(load: dict, bib_path: str, *, drop: bool) -> list[tuple[int, int, str]]:
    """The edits that make ``load`` read sqa-refs.bib (first: an entry there may be named by a
    ``crossref`` in no other file) and, with ``drop``, no longer the emptied ``bib_path``."""
    start, end = load["inner"]
    if load["command"] == "bibliography":
        names = [n for n in load["names"] if not (drop and _is_file(n, load["path"], bib_path))]
        names = names if load["managed"] and names else [MANAGED, *names]
        return [] if names == load["names"] else [(start, end, ",".join(names))]
    if load["managed"]:  # biblatex loads one file per command; the emptied one does no harm
        return []
    if drop:
        return [(start, end, refs.BIB_PATH)]
    return [(load["start"], load["start"], f"\\addbibresource{{{refs.BIB_PATH}}}\n")]


# ── plan ─────────────────────────────────────────────────────────────────────────────


def _bib_file(conn, who: Who, file_id: str) -> dict:
    row = P.text_file(conn, who.project_id, file_id)
    if not row["path"].lower().endswith(".bib"):
        raise AccessError(f"{row['path']} is not a .bib file.", "invalid", 422)
    P.require_writable(row)
    return row


def _editor(who: Who) -> None:
    who.require("editor")
    if who.is_guest:  # like every paper change: never share-link visitors
        raise AccessError("Share-link guests cannot change papers.", "forbidden", 403)


def _parsed(text: str) -> tuple[list[bibtex.BibEntry], list[dict]]:
    try:
        return bibtex.parse_file(text)
    except bibtex.BibtexError as exc:
        raise AccessError(str(exc), "invalid_bibtex", 422) from exc


def plan(conn, who: Who, file_id: str) -> dict:
    """What moving would do: ``{path, rows, problems, loads, asks}``. ``rows`` as in the import preview;
    ``asks``: sqa-refs has to be added to the documents in ``loads`` before entries can leave the file."""
    _editor(who)
    row = _bib_file(conn, who, file_id)
    found = bibtex.preview(conn, who.project_id, P.read_text(conn, row["id"]))
    loads = _loads(conn, who.project_id, row["path"])
    return jsonable({"path": row["path"], **found,
                     "loads": [{k: ld[k] for k in ("path", "line", "command", "managed")} for ld in loads],
                     "asks": any(not ld["managed"] for ld in loads)})


# ── move ─────────────────────────────────────────────────────────────────────────────


def _blocked(entries: list[bibtex.BibEntry], problems: list[dict]) -> dict[str, str]:
    """Entries that cannot leave the file, whatever paper they are: key → reason."""
    out = {p["key"]: "duplicate_key" for p in problems if p["code"] == "duplicate_key"}
    parents = {e.fields["crossref"].lower() for e in entries if e.fields.get("crossref")}
    for e in entries:
        if e.key.lower() in parents:
            out.setdefault(e.key, "crossref_parent")
        elif not bibtex.safe_key(e.key):
            out.setdefault(e.key, "unusable_key")
    return out


def _take_key(conn, project_id: str, paper_id: str, key: str, cited: set[str]) -> str | None:
    """Make ``key`` (so far defined by the user's .bib) the paper's managed key; else why not."""
    conn.execute("DELETE FROM project_bib_keys WHERE project_id = %s AND key = %s AND source = 'user'",
                 (str(project_id), key))
    have = refs.managed_keys(conn, project_id).get(paper_id)
    if have == key:
        return None
    if conn.execute("SELECT 1 FROM project_bib_keys WHERE project_id = %s AND key = %s",
                    (str(project_id), key)).fetchone():
        return "key_taken"
    if have in cited:
        return "cited_under_other_key"
    if have:
        conn.execute("UPDATE project_bib_keys SET key = %s, pinned = true WHERE project_id = %s AND key = %s",
                     (key, str(project_id), have))
    else:
        conn.execute("INSERT INTO project_bib_keys (project_id, key, paper_id, source, pinned) "
                     "VALUES (%s, %s, %s, 'managed', true)", (str(project_id), key, paper_id))
    return None


def _apply(conn, who: Who, row: dict, text: str, edits: list[tuple[int, int, str]]) -> None:
    if not edits:
        return
    P.require_writable(row)
    try:
        _ext.ydocs().apply_edits(conn, str(row["id"]), edits, who.actor(),
                                 expect={s: text[s:e] for s, e, _ in edits})
    except ValueError as exc:
        raise AccessError(f"{row['path']} changed meanwhile; try again.", "conflict", 409) from exc


def _edit_documents(conn, who: Who, loads: list[dict], bib_path: str, *, drop: bool) -> list[str]:
    changed = []
    for file_id in dict.fromkeys(str(ld["file"]["id"]) for ld in loads):
        mine = [ld for ld in loads if str(ld["file"]["id"]) == file_id]
        edits, managed = [], mine[0]["managed"]
        for ld in mine:  # the first command loads sqa-refs, a second one must not load it again
            edits += _edited_command({**ld, "managed": managed}, bib_path, drop=drop)
            managed = True
        _apply(conn, who, mine[0]["file"], mine[0]["text"], edits)
        if edits:
            changed.append(mine[0]["path"])
    return changed


def _decisions(conn, who: Who, entries: list[bibtex.BibEntry], keys: list[str] | None,
               given: dict[str, str]) -> dict[str, str]:
    """How to import each entry. Chosen ones (``keys``) follow the match, else become a new paper; when
    none were chosen, an entry that may or may not be a paper the project has is left to the user."""
    unsure = set() if keys is not None else {
        e.key for e in entries if bibtex.match(conn, who.project_id, e)["match"] == "ambiguous"}
    return {e.key: "auto" for e in entries if e.key not in unsure} | given


def _import(conn, who: Who, entries: list[bibtex.BibEntry], decisions: dict[str, str]) -> tuple[dict, dict]:
    """Import ``entries``; ``(counts, key → paper id)``."""
    counts, papers = {"added": 0, "created": 0}, {}
    for entry in entries:
        done = bibtex.import_entry(conn, who.project_id, entry, decisions.get(entry.key),
                                   user_id=who.user_id, by_agent=bool(who.token_id))
        if done:
            papers[entry.key] = done[0]
            counts["added"] += 1
            counts["created"] += int(done[1])
    return counts, papers


def move(conn, who: Who, file_id: str, *, keys: list[str] | None = None,
         decisions: dict[str, str] | None = None, add_to_bibliography: bool = False) -> dict:
    """Move the entries ``keys`` (default: every paper) → ``{added, created, moved, kept, copied_only,
    changed, emptied, problems}``. ``copied_only``: the .bib was left as it is (see the module)."""
    _editor(who)
    row = _bib_file(conn, who, file_id)
    refs._lock(conn, who.project_id)
    text = P.read_text(conn, row["id"])
    entries, problems = _parsed(text)
    chosen = {e.key for e in entries if not bibtex.is_other(e)} if keys is None else set(keys)
    wanted = [e for e in bibtex.with_parents(entries) if e.key in chosen]
    loads = _loads(conn, who.project_id, row["path"])
    leaves = bool(loads) and (add_to_bibliography or all(ld["managed"] for ld in loads))
    counts, papers = _import(conn, who, wanted, _decisions(conn, who, wanted, keys, decisions or {}))
    out = {**counts, "moved": [], "kept": [], "copied_only": not leaves, "changed": [], "emptied": False,
           "problems": problems}
    if leaves:
        _leave(conn, who, row, text, loads, papers, _blocked(entries, problems), out)
    kept = {k["key"] for k in out["kept"]}
    out["kept"] += [{"key": e.key, "reason": "no_match"} for e in wanted
                    if e.key not in papers and e.key not in kept]
    refs.regenerate(conn, who.project_id)
    refs.sync_user_bibs(conn, who.project_id)
    return jsonable(out)


def _leave(conn, who: Who, row: dict, text: str, loads: list[dict], papers: dict[str, str],
           blocked: dict[str, str], out: dict) -> None:
    """Take the imported entries out of the .bib under their own keys and load sqa-refs."""
    cited, taken = refs.cited_keys(conn, who.project_id), set()
    for key, paper_id in papers.items():
        reason = blocked.get(key) or ("cited_under_other_key" if paper_id in taken else None) \
            or _take_key(conn, who.project_id, paper_id, key, cited)
        if reason:
            out["kept"].append({"key": key, "reason": reason})
        else:
            taken.add(paper_id)
            out["moved"].append(key)
    if not out["moved"]:
        return
    spans = bibtex.entry_spans(text)
    _apply(conn, who, row, text, [(*spans[key], "") for key in out["moved"]])
    left, unread = _parsed(P.read_text(conn, row["id"]))
    out["emptied"] = not left and not unread
    out["changed"] = [row["path"],
                      *_edit_documents(conn, who, loads, row["path"], drop=out["emptied"])]
