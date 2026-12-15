"""Citing a paper item at a place of a .tex file: ``\\cite{key}`` (or a quotation of the item plus the cite)
and a citation claim on the sentence around it with the item as evidence, in one step.

The editor does the same when an item is dragged from the literature into the manuscript (the text edit
runs in the browser there, so one undo step takes it back: ``frontend/.../latex/citeDrop.ts`` mirrors
:func:`cite_edit` / :func:`quote_edit`); agents call :func:`cite_item` through the ``cite_item`` tool.

Rules: a drop inside the braces of a ``\\cite…{…}`` or right after one (only spaces between) appends
the key to it instead of nesting a second command; a new cite after a letter or digit gets a tie
(``word~\\cite{key}``). A quotation is ``\\enquote{…}`` when any .tex file of the project loads csquotes,
else ````…''``, LaTeX-escaped and capped at :data:`MAX_QUOTE_CHARS`. When a claim already covers the
cite, the item joins its evidence instead of making a second claim.
"""

from __future__ import annotations

import re

from ..access.common import AccessError
from . import _ext, claims, evidence, latex, refs
from . import project as P
from .project import Who

MAX_QUOTE_CHARS = 400
_CITE_CMD = r"\\(?!nocite\b)[A-Za-z]*[cC]ite[A-Za-z]*\*?(?:[ \t]*\[[^\]\n]*\]){0,2}[ \t]*"
_CITE_TAIL = re.compile(_CITE_CMD + r"\{([^{}\n]*)\}[ \t]*$")
_CITE_OPEN = re.compile(_CITE_CMD + r"\{([^{}\n]*)$")
_USEPACKAGE = re.compile(r"\\(?:usepackage|RequirePackage)\s*+(?:\[[^\]]*\])?\s*+\{([^}]*)\}")
_SPECIAL = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "%": r"\%",
            "#": r"\#", "_": r"\_", "^": r"\^{}", "~": r"\~{}"}


def _keys(group: str) -> list[str]:
    return [k.strip() for k in group.split(",") if k.strip()]


def _append(text: str, cmd_start: int, open_brace: int, close: int, key: str) -> dict:
    """Add ``key`` to the key group ``text[open_brace + 1:close]`` (nothing when it is there)."""
    group = text[open_brace + 1:close]
    sep = "" if not group.strip() or group.rstrip().endswith(",") else ","
    insert = "" if key in _keys(group) else sep + key
    return {"from": close, "to": close, "insert": insert, "span_start": cmd_start, "cite_start": cmd_start,
            "cite_end": close + 1 + len(insert)}


def _adjacent_cite(text: str, offset: int, key: str) -> dict | None:
    """The edit that appends ``key`` to a cite the offset is inside of or right behind, if any."""
    before = text[:offset]
    line_start = before.rfind("\n") + 1
    inside = _CITE_OPEN.search(before, line_start)
    if inside:
        close = text.find("}", offset)
        if close >= 0 and "\n" not in text[offset:close] and "{" not in text[offset:close]:
            return _append(text, inside.start(), inside.start(1) - 1, close, key)
    tail = _CITE_TAIL.search(before, line_start)
    if tail:
        return _append(text, tail.start(), tail.start(1) - 1, tail.end(1), key)
    return None


def _lead(text: str, offset: int) -> str:
    prev = text[offset - 1] if offset > 0 else "\n"
    if prev.isalnum():
        return "~"
    return "" if prev.isspace() or prev in "~([{" else " "


def _trail(text: str, offset: int) -> str:
    return " " if offset < len(text) and text[offset].isalnum() else ""


def cite_edit(text: str, offset: int, key: str) -> dict:
    """``{from, to, insert, span_start, cite_start, cite_end}``: where ``\\cite{key}`` goes for a drop at
    ``offset`` (``cite_start``/``cite_end``: the cite command in the text after the edit; ``span_start``:
    where the inserted passage starts, for the claim's sentence)."""
    offset = max(0, min(offset, len(text)))
    merged = _adjacent_cite(text, offset, key)
    if merged:
        return merged
    lead, cite = _lead(text, offset), f"\\cite{{{key}}}"
    start = offset + len(lead)
    return {"from": offset, "to": offset, "insert": lead + cite + _trail(text, offset), "span_start": start,
            "cite_start": start, "cite_end": start + len(cite)}


def latex_escape(text: str) -> str:
    """Plain text as LaTeX source: whitespace collapsed, special characters escaped."""
    return "".join(_SPECIAL.get(c, c) for c in " ".join(str(text or "").split()))


def quote_text(text: str, limit: int = MAX_QUOTE_CHARS) -> str:
    """The escaped quotation of ``text``, cut at a word boundary to ``limit`` characters (``\\ldots``)."""
    flat = " ".join(str(text or "").split())
    if len(flat) <= limit:
        return latex_escape(flat)
    cut = flat[:limit]
    space = cut.rfind(" ")
    cut = cut[:space] if space > limit * 0.6 else cut
    return latex_escape(cut.rstrip(" ,;:")) + r"~\ldots{}"


def quote_edit(text: str, offset: int, key: str, quote: str, csquotes: bool) -> dict:
    """A quotation of ``quote`` followed by ``\\cite{key}``; ``span_start`` is the quotation's start."""
    offset = max(0, min(offset, len(text)))
    body = quote_text(quote)
    quoted = f"\\enquote{{{body}}}" if csquotes else f"``{body}''"
    lead, cite = _lead(text, offset).replace("~", " "), f"~\\cite{{{key}}}"
    start = offset + len(lead)
    return {"from": offset, "to": offset, "insert": lead + quoted + cite + _trail(text, offset),
            "span_start": start, "cite_start": start + len(quoted) + 1,
            "cite_end": start + len(quoted) + len(cite)}


def loads_csquotes(text: str) -> bool:
    masked = latex.mask_comments(text or "")
    return any("csquotes" in (p.strip() for p in m.group(1).split(",")) for m in _USEPACKAGE.finditer(masked))


def _position(text: str, after: str | None, offset: int | None) -> int:
    from .agent import find_unique

    if after:
        return find_unique(text, after) + len(after)
    if offset is None or not 0 <= int(offset) <= len(text):
        raise AccessError(f"give `after` (unique text) or an offset within 0..{len(text)}", "invalid", 422)
    return int(offset)


def _project_csquotes(conn, project_id: str) -> bool:
    return any(loads_csquotes(P.read_text(conn, f["id"])) for f in P.tex_files(conn, project_id))


def _link_claim(conn, who: Who, file_id: str, existing: str | None, span: tuple[int, int],
                paper_id: str, item_key: str, external: bool) -> dict:
    """The claim that covered the place gets the evidence; else a citation claim on the sentence around
    ``span`` (the inserted cite or quotation, offsets of the text after the edit)."""
    if existing:
        claims.add_evidence(conn, who, existing, paper_id, item_key, external=external)
        return claims.get_claim(conn, who.project_id, existing, external=external)
    ctx = latex.claim_context(P.read_text(conn, file_id), *span)
    return claims.create(conn, who, file_id=file_id, start=ctx["sentence_start"], end=ctx["sentence_end"],
                         kind="citation", evidence_refs=[{"paper": paper_id, "item_key": item_key}],
                         external=external)


def _place(conn, who: Who, file_id: str, edit: dict, text: str) -> str | None:
    """Apply ``edit``; returns the claim that covered the place before (a cite appended to stays inside)."""
    before = (min(edit["cite_start"], edit["from"]), edit["from"])
    existing = claims.covering(conn, who.project_id, file_id, *before)
    if edit["insert"]:
        _ext.ydocs().apply_edits(conn, file_id, [(edit["from"], edit["to"], edit["insert"])], who.actor(),
                                 expect={edit["from"]: text[edit["from"]:edit["to"]]})
    return existing


def cite_item(conn, who: Who, *, path: str, paper: str, item_key: str | None = None, after: str | None = None,
              offset: int | None = None, quote: bool = False, external: bool = False) -> dict:
    """Cite an item of a project paper in a .tex file (after the unique text ``after`` or at ``offset``)
    and link the sentence as a claim with the item as evidence. Editors only."""
    who.require("editor")
    row = P.text_file(conn, who.project_id, path=path)
    P.require_writable(row)
    if not row["path"].lower().endswith((".tex", ".ltx")):
        raise AccessError(f"{row['path']} is not a .tex file", "invalid", 422)
    paper_row, item = evidence.resolve_item(conn, who.project_id, paper, item_key, external=external)
    key = refs.add(conn, who.project_id, user_id=who.user_id, paper_id=str(paper_row["id"]),
                   external=external)["key"]
    text, fid = P.read_text(conn, row["id"]), str(row["id"])
    at = _position(text, after, offset)
    edit = (quote_edit(text, at, key, item.get("text") or "", _project_csquotes(conn, who.project_id))
            if quote else cite_edit(text, at, key))
    existing = _place(conn, who, fid, edit, text)
    claim = _link_claim(conn, who, fid, existing, (edit["span_start"], edit["cite_end"]),
                        str(paper_row["id"]), item["key"], external)
    return {"path": row["path"], "key": key, "claim_id": claim["id"], "paper": paper_row["ref"],
            "paper_id": str(paper_row["id"]), "item_key": item["key"], "inserted": edit["insert"],
            "range": {"start": edit["from"], "end": edit["from"] + len(edit["insert"]),
                      "line": latex.line_of(text, edit["from"])},
            "claim_range": {"start": claim["anchor"]["start"], "end": claim["anchor"]["end"]},
            "quoted_chars": min(len(item.get("text") or ""), MAX_QUOTE_CHARS) if quote else 0}
