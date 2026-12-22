"""BibTeX: parsing, key making, serialising, and import (preview → commit) into a project."""

from __future__ import annotations

import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from typing import Any

from . import identifiers, papers, project_papers
from .access.visibility import project_paper
from .identifiers import Identifier

MAX_BIBTEX_BYTES = 5 * 1024 * 1024
# Linear on any field: possessive separator runs (``\s*:?\s*`` tried every split of a whitespace run) and an
# old-style archive name of at most 20 letters (an open ``+`` re-read the rest of the field at every
# "arxiv", quadratic in a field like "arxivarxiv…"). What follows a run never starts with a character of
# the run, so possessive matching finds what backtracking found.
_ARXIV_MENTION = re.compile(
    r"(?:arXiv\s*+:?+\s*+|abs/)(\d{4}\.\d{4,5}|[a-z\-]{1,20}+(?:\.[A-Z]{2})?/\d{7})", re.IGNORECASE
)


@dataclass
class BibEntry:
    key: str
    type: str
    fields: dict[str, str] = field(default_factory=dict)


class BibtexError(ValueError):
    """A BibTeX problem; ``line`` (1-based) where it is known, then also in the message."""

    def __init__(self, message: str, line: int | None = None) -> None:
        super().__init__(f"Line {line}: {message}" if line else message)
        self.line = line
        self.reason = message


KEY_RE = re.compile(r"^[A-Za-z0-9_:./+\-]{1,100}$")  # a citation key BibTeX and \cite accept
_TYPE_RE = re.compile(r"^[A-Za-z]{1,40}$")
MAX_ENTRY_BYTES = 64 * 1024


# ── parsing (pure) ──────────────────────────────────────────────────────────────────


def _one_group(s: str) -> bool:
    """Whether the braces around ``s`` belong to each other (``{BERT} and {GPT}`` is not one group)."""
    if len(s) < 2 or s[0] != "{" or s[-1] != "}":
        return False
    depth = 0
    for i, ch in enumerate(s):
        depth += (ch == "{") - (ch == "}")
        if depth == 0:
            return i == len(s) - 1
    return False


def _value(value: Any, *, enclosed: bool = False) -> str:
    """A field's value as written, whitespace collapsed; ``enclosed``: its own delimiters are still there."""
    s = str(value or "").strip()
    if enclosed and (_one_group(s) or (len(s) >= 2 and s[0] == s[-1] == '"')):
        s = s[1:-1]
    return " ".join(s.split())


def _plain(value: str | None) -> str:
    """An identifier-like value (doi, url, eprint) without protecting braces."""
    s = (value or "").strip()
    while _one_group(s):
        s = s[1:-1].strip()
    return s


def _entry(entry, *, enclosed: bool = False) -> BibEntry:
    fields: dict[str, str] = {}
    for f in entry.fields:  # of a field given twice BibTeX uses the first
        fields.setdefault(f.key.lower(), _value(f.value, enclosed=enclosed))
    return BibEntry(key=entry.key, type=entry.entry_type.lower(), fields=fields)


def parse_file(text: str) -> tuple[list[BibEntry], list[dict[str, Any]]]:
    """``(entries, problems)`` of a BibTeX file. Values stay as written minus their delimiters, so
    protecting braces survive. Nothing is dropped silently: ``problems`` holds ``{code, key, line,
    detail}`` for a ``duplicate_field`` (the entry is kept with the first value, as BibTeX does), a
    ``duplicate_key`` (the first entry counts) and an entry that cannot be read (``unreadable``)."""
    import bibtexparser
    from bibtexparser import model

    if len(text.encode("utf-8", "ignore")) > MAX_BIBTEX_BYTES:
        raise BibtexError("BibTeX file too large")
    library = bibtexparser.parse_string(text)
    found = [(e.start_line, _entry(e)) for e in library.entries]
    keys = {e.key for _, e in found}
    problems = []
    for block in sorted(library.failed_blocks, key=lambda b: b.start_line or 0):
        inner = getattr(block, "ignore_error_block", None)
        problem = {"code": "unreadable", "key": getattr(inner, "key", None),
                   "line": (block.start_line or 0) + 1, "detail": ""}
        if isinstance(block, model.DuplicateFieldKeyBlock):
            problem.update(code="duplicate_field", detail=", ".join(sorted(block.duplicate_keys)))
            if inner.key in keys:
                problem.update(code="duplicate_key", detail="")
            else:
                keys.add(inner.key)
                found.append((block.start_line or 0, _entry(inner, enclosed=True)))
        elif isinstance(block, model.DuplicateBlockKeyBlock):
            problem.update(code="duplicate_key", key=block.key)
        else:
            head = re.match(r"\s*@\s*\w+\s*[{(]\s*([^,\s{}()]+)", str(block.raw or ""))
            failure = _failure(text, block)
            problem.update(key=head.group(1) if head else None, line=failure.line, detail=failure.reason)
        problems.append(problem)
    return [e for _, e in sorted(found, key=lambda item: item[0])], problems


def parse_entries(text: str) -> list[BibEntry]:
    """The readable entries of a BibTeX string (:func:`parse_file` also names the problems)."""
    return parse_file(text)[0]


# Entry types that name no paper: they stay in the user's .bib unless someone picks them.
_OTHER_TYPES = frozenset(("online", "www", "electronic", "webpage", "software", "dataset", "proceedings",
                          "mvproceedings", "manual"))


def is_other(entry: BibEntry) -> bool:
    """Whether the entry is no paper: a website, software, whole proceedings, or a ``@misc`` that only
    names a link. A DOI or arXiv id makes everything but proceedings a paper."""
    if entry.type in ("proceedings", "mvproceedings"):
        return True
    if identifier_for(entry.fields):
        return False
    linked = entry.type == "misc" and any(entry.fields.get(n) for n in ("url", "howpublished"))
    return entry.type in _OTHER_TYPES or linked


def with_parents(entries: list[BibEntry]) -> list[BibEntry]:
    """``entries`` with what they inherit through ``crossref`` written into them (a proceedings' title is
    the ``booktitle``), so each one stands alone in ``sqa-refs.bib``, whatever file its parent is in."""
    by_key = {e.key.lower(): e for e in entries}
    out = []
    for e in entries:
        parent = by_key.get(e.fields.get("crossref", "").lower())
        if parent is None or parent is e:
            out.append(e)
            continue
        inherited = {("booktitle" if k == "title" else k): v for k, v in parent.fields.items()
                     if k not in ("crossref", "key") and not (k == "title" and "booktitle" in parent.fields)}
        own = {k: v for k, v in e.fields.items() if k != "crossref"}
        out.append(BibEntry(e.key, e.type, {**own, **{k: v for k, v in inherited.items() if k not in own}}))
    return out


def entry_spans(text: str) -> dict[str, tuple[int, int]]:
    """Key → ``(start, end)`` of each readable entry in ``text``, the blank lines after it included."""
    import bibtexparser
    from bibtexparser import model

    library = bibtexparser.parse_string(text)
    starts = [0, *(m.end() for m in re.finditer("\n", text))]
    out: dict[str, tuple[int, int]] = {}
    twice = [b.ignore_error_block for b in library.failed_blocks
             if isinstance(b, model.DuplicateFieldKeyBlock)]
    for entry in [*library.entries, *twice]:
        raw = str(entry.raw).strip()
        start = text.find(raw, starts[min(entry.start_line or 0, len(starts) - 1)])
        if start < 0:
            continue
        end = start + len(raw)
        while end < len(text) and text[end] in " \t\r\n":
            end += 1
        out.setdefault(entry.key, (start, end))
    return out


def _failure(text: str, block) -> BibtexError:
    """The parser's reason for a failed block, at the line where it gave up."""
    error = getattr(block, "error", None)
    reason = getattr(error, "abort_reason", None) or str(error or "cannot parse this entry")
    reason = reason.split(".Note:")[0].strip()
    end = getattr(error, "end_index", None)
    line = text.count("\n", 0, end) + 1 if isinstance(end, int) else block.start_line + 1
    return BibtexError(reason, line)


def _check_block(text: str, block) -> None:
    from bibtexparser import model

    line = block.start_line + 1
    if isinstance(block, model.ParsingFailedBlock):
        raise _failure(text, block)
    if isinstance(block, model.ImplicitComment | model.ExplicitComment):
        if any(ln.strip() and not ln.strip().startswith("%") for ln in str(block.comment).splitlines()):
            raise BibtexError("text outside the entry (comments start with %)", line)
    elif not isinstance(block, model.Entry):
        raise BibtexError("only a single @entry is allowed here (no @string or @preamble)", line)


def _balanced(value: str) -> bool:
    depth = 0
    for i, ch in enumerate(value):
        if ch in "{}" and i and value[i - 1] == "\\":
            continue
        depth += 1 if ch == "{" else -1 if ch == "}" else 0
        if depth < 0:
            return False
    return depth == 0


def _entry_fields(entry) -> dict[str, str]:
    fields: dict[str, str] = {}
    for f in entry.fields:
        name, value, line = f.key.lower(), " ".join(str(f.value).split()), f.start_line + 1
        if name in fields:
            raise BibtexError(f"the field {name!r} appears twice", line)
        if not _balanced(value):
            raise BibtexError(f"unbalanced braces in the field {name!r} (a missing comma?)", line)
        fields[name] = value
    return fields


def parse_one(text: str) -> BibEntry:
    """Exactly one entry (the per-paper editor): field names lower-cased, values as written minus their
    outer braces/quotes, whitespace collapsed. ``BibtexError`` with the line number on any problem."""
    import bibtexparser

    if len(text.encode("utf-8", "ignore")) > MAX_ENTRY_BYTES:
        raise BibtexError("the entry is too large")
    try:
        library = bibtexparser.parse_string(text)
    except Exception as exc:  # noqa: BLE001 - parser internals; the user gets a readable message
        raise BibtexError(f"cannot parse the entry ({exc})") from exc
    for block in library.blocks:
        _check_block(text, block)
    if len(library.entries) != 1:
        raise BibtexError(f"expected exactly one entry, found {len(library.entries)}")
    entry = library.entries[0]
    line = entry.start_line + 1
    if not KEY_RE.match(entry.key or ""):
        raise BibtexError("the entry needs a citation key (letters, digits and _ : . / + -)", line)
    if not _TYPE_RE.match(entry.entry_type or ""):
        raise BibtexError(f"{entry.entry_type!r} is not an entry type", line)
    fields = _entry_fields(entry)
    if not fields:
        raise BibtexError("the entry has no fields", line)
    return BibEntry(entry.key, entry.entry_type.lower(), fields)


def locate(text: str, key: str) -> tuple[str, int] | None:
    """``(entry text as written, 1-based line)`` of the entry ``key`` in a .bib text, or None."""
    import bibtexparser

    try:
        entries = bibtexparser.parse_string(text).entries
    except Exception:  # noqa: BLE001 - a broken user .bib only hides the entry
        return None
    for entry in entries:
        if entry.key == key:
            return str(entry.raw).strip(), entry.start_line + 1
    return None


def clean_latex(text: str) -> str:
    """Readable text from a BibTeX value: drop braces, simple accents commands and escapes."""
    s = re.sub(r"\\[`'^\"~=.uvHc]\{?([A-Za-z])\}?", r"\1", text or "")
    s = re.sub(r"\\(?:textit|textbf|emph|texttt|mathrm)\{([^{}]*)\}", r"\1", s)
    s = s.replace("\\&", "&").replace("\\%", "%").replace("\\_", "_").replace("--", "–")
    s = re.sub(r"[{}]", "", s)
    return " ".join(s.split())


def identifier_for(fields: dict[str, str]) -> Identifier | None:
    """DOI or arXiv id named by an entry (doi, eprint, journal "arXiv:…"/"CoRR abs/…", url)."""
    fields = {k: _plain(v) for k, v in fields.items()}
    if fields.get("doi"):
        ident = identifiers.parse(fields["doi"]) or identifiers.parse("doi:" + fields["doi"])
        if ident:
            return ident
    prefix = (fields.get("archiveprefix") or fields.get("eprinttype") or "").lower()
    if fields.get("eprint") and (prefix in ("arxiv", "") ):
        aid = identifiers.normalize_arxiv(fields["eprint"])
        if aid:
            return Identifier("arxiv", aid)
    for name in ("journal", "volume", "note", "howpublished"):
        m = _ARXIV_MENTION.search(fields.get(name, ""))
        if m:
            return Identifier("arxiv", identifiers.normalize_arxiv(m.group(1)) or m.group(1))
    if fields.get("url"):
        return identifiers.parse(fields["url"])
    return None


def _name_parts(value: str) -> list[str]:
    """The names of an author field: split at ``and`` outside braces, so ``{Food and Agriculture}`` is one."""
    parts, depth, start = [], 0, 0
    for m in re.finditer(r"[{}]|\s(?:and)(?=\s)", value, re.IGNORECASE):
        if m.group(0) == "{":
            depth += 1
        elif m.group(0) == "}":
            depth = max(0, depth - 1)
        elif depth == 0:
            parts.append(value[start:m.start()])
            start = m.end()
    return [*parts, value[start:]]


def split_authors(value: str) -> list[dict[str, str]]:
    """``Last, First and First Last`` → ``[{"name": "First Last"}, …]``; a braced name stays whole."""
    out = []
    for raw in _name_parts(" ".join((value or "").split())):
        whole = _one_group(raw.strip())
        part = clean_latex(raw)
        if not part or part.lower() == "others":
            continue
        if "," in part and not whole:
            last, first = part.split(",", 1)
            part = f"{first.strip()} {last.strip()}".strip()
        out.append({"name": part})
    return out


def entry_meta(entry: BibEntry) -> dict[str, Any]:
    """Paper fields (title, authors, year, venue) from an entry."""
    f = entry.fields
    year = re.search(r"\d{4}", f.get("year") or f.get("date") or "")  # biblatex writes ``date``
    return {
        "title": clean_latex(f.get("title", "")),
        "authors": split_authors(f.get("author", "")),
        "year": int(year.group(0)) if year else None,
        "venue": clean_latex(f.get("journal") or f.get("journaltitle") or f.get("booktitle")
                             or f.get("publisher") or ""),
    }


def make_key(authors: list[dict], year: int | None, title: str, taken: set[str]) -> str:
    """Stable citation key ``<lastname><year><firstword>`` made unique with a/b/c suffixes."""
    last = (authors[0]["name"].split()[-1] if authors and authors[0].get("name") else "anon")
    word = next((w for w in identifiers.normalize_title(title).split()
                 if w not in {"a", "an", "the", "on", "of", "towards", "toward"}), "paper")
    base = re.sub(r"[^a-z0-9]", "", _ascii(last).lower()) + str(year or "") + word
    key, n = base, 0
    while key in taken:
        key = base + "abcdefghijklmnopqrstuvwxyz"[n % 26] + ("" if n < 26 else str(n // 26))
        n += 1
    taken.add(key)
    return key


def _ascii(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


_KEY_JUNK = re.compile(r"[\s{}(),=\"#%\\]+")
_NAME_JUNK = re.compile(r"[^A-Za-z0-9_\-]+")


def safe_key(key: str) -> bool:
    """Whether ``serialize`` writes ``key`` unchanged."""
    return bool(key) and not _KEY_JUNK.search(key)


_MONTHS = frozenset("jan feb mar apr may jun jul aug sep oct nov dec".split())


def balanced(value: str) -> str:
    """``value`` with its braces balanced, so it can never close its field: a ``}`` without a matching
    ``{`` is dropped and unclosed ``{`` are closed at the end (BibTeX counts braces even after a
    backslash, so ``\\}`` counts too)."""
    out, depth = [], 0
    for ch in str(value):
        if ch == "}":
            if depth == 0:
                continue
            depth -= 1
        elif ch == "{":
            depth += 1
        out.append(ch)
    return "".join(out) + "}" * depth


def serialize(entries: list[BibEntry]) -> str:
    """BibTeX text with braces around every value; values brace-balanced, keys, types and field
    names stripped of what could end them (ADR 3 §2: no value escapes its field)."""
    blocks = []
    for e in entries:
        lines = [f"@{_NAME_JUNK.sub('', e.type) or 'misc'}{{{_KEY_JUNK.sub('', e.key)},"]
        for name, value in e.fields.items():
            name = _NAME_JUNK.sub("", str(name))
            if name == "month" and str(value).lower() in _MONTHS:
                lines.append(f"  month = {str(value).lower()},")  # the style's macro, not the word "jan"
            elif value and name:
                lines.append(f"  {name} = {{{balanced(value)}}},")
        lines.append("}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def stored_form(entry: BibEntry) -> dict[str, Any]:
    """An entry as ``project_papers.entry`` holds it (jsonb loses key order, ``order`` keeps it)."""
    return {"type": entry.type, "fields": entry.fields, "order": list(entry.fields)}


# ── preview / import into a project (database) ─────────────────────────────────────


def _own_paper(conn, project_id: str, ident: Identifier | None, meta: dict[str, Any]) -> dict | None:
    """The project's own paper with the entry's identifier, else one with its title that may be the same
    work; never another project's row (ADR 3 §2)."""
    ids = papers.candidate_ids(conn, ident.ref, project_id) if ident else []
    if ids:
        return papers.get(conn, ids[0])
    if not identifiers.title_alias(meta["title"]):
        return None
    for paper_id in papers.candidate_ids(conn, meta["title"], project_id):
        paper = papers.get(conn, paper_id)
        if paper and not _another_work(ident, meta["year"], paper):
            return paper
    return None


def _another_work(ident: Identifier | None, year: int | None, paper: dict) -> bool:
    """Whether a paper with the entry's title is another work: another year, or another DOI or arXiv id."""
    if year and paper["year"] and int(paper["year"]) != year:
        return True
    column = {"doi": "doi", "arxiv": "arxiv_id"}.get(ident.kind) if ident else None
    known = identifiers.parse(paper[column]) if column and paper[column] else None
    return bool(known and known.kind == ident.kind and known.value.lower() != ident.value.lower())


def match(conn, project_id: str, entry: BibEntry) -> dict[str, Any]:
    ident = identifier_for(entry.fields)
    meta = entry_meta(entry)
    row: dict[str, Any] = {"key": entry.key, "type": entry.type, "title": meta["title"],
                           "year": meta["year"], "identifier": ident.ref if ident else None,
                           "paper_id": None, "has_pdf": False, "in_project": False, "candidates": [],
                           "other": is_other(entry)}
    paper = _own_paper(conn, project_id, ident, meta)
    if paper:
        row.update(match="existing", paper_id=str(paper["id"]), has_pdf=bool(paper["current_file_id"]),
                   state=paper["state"],
                   in_project=project_paper(conn, project_id, str(paper["id"])) is not None)
    elif ident or identifiers.title_alias(meta["title"]):
        row["match"] = "new"
        if not ident:
            row["candidates"] = _title_candidates(conn, project_id, meta["title"])
            if row["candidates"]:
                row["match"] = "ambiguous"
    else:
        row["match"] = "ambiguous"
    return row


def _title_candidates(conn, project_id: str, title: str) -> list[dict]:
    return conn.execute(
        """SELECT p.id::text AS paper_id, p.ref, p.title, p.year FROM papers p
           WHERE p.search_tsv @@ plainto_tsquery('english', %s)
             AND p.project_id = %s
           ORDER BY ts_rank(p.search_tsv, plainto_tsquery('english', %s)) DESC LIMIT 3""",
        (title, str(project_id), title),
    ).fetchall()


def preview(conn, project_id: str, text: str) -> dict[str, list[dict[str, Any]]]:
    """``{rows, problems}``: one row per readable entry (``match``: ``existing`` | ``new`` |
    ``ambiguous``; ``other``: not a paper, see :func:`is_other`) and :func:`parse_file`'s problems."""
    entries, problems = parse_file(text)
    return {"rows": [match(conn, project_id, e) for e in entries], "problems": problems}


def _choice(conn, project_id: str, row: dict, decision: str | None) -> str | None:
    """The paper id or ``new`` to import an entry as; None leaves it out."""
    if decision is None and row["other"]:
        return None
    if decision in (None, "auto"):
        auto = {"existing": row["paper_id"], "new": "new"}
        return auto.get(row["match"], "new" if decision == "auto" else None)
    if decision == "skip" or decision != "new" and not _linkable(conn, project_id, decision):
        return None
    return decision


def import_entry(conn, project_id: str, entry: BibEntry, decision: str | None, *, user_id: str | None,
                 by_agent: bool = False) -> tuple[str, bool] | None:
    """Hold the entry's paper in the project with its key and entry: ``(paper id, newly registered)``,
    or None when it is left out (``decision`` as in :func:`commit`)."""
    row = match(conn, project_id, entry)
    choice, created = _choice(conn, project_id, row, decision), False
    if not choice:
        return None
    if choice == "new":
        choice, created = _paper_for_entry(conn, project_id, entry, row, user_id)
    project_papers.link(conn, project_id, choice, user_id=user_id, source="bibtex", by_agent=by_agent,
                        bibtex_key=entry.key, entry=stored_form(entry))
    return str(choice), created


def commit(conn, project_id: str, text: str, *, user_id: str | None,
           decisions: dict[str, str] | None = None, by_agent: bool = False) -> dict[str, Any]:
    """Import entries into a project (``project_papers`` source ``bibtex`` with key and entry).

    ``decisions`` maps an entry key to a paper id, ``"new"``, ``"skip"`` or ``"auto"`` (existing
    paper if matched, else new); without a decision ambiguous entries and those that are no paper are
    skipped. New papers are registered and show as missing PDF in the project; newly held ones an agent
    token imports (``by_agent``) start confidential (``project_papers.link``). Counts, the
    ``skipped_keys`` and the file's ``problems``.
    """
    entries, problems = parse_file(text)
    out: dict[str, Any] = {"added": 0, "created": 0, "skipped": 0, "skipped_keys": [], "problems": problems}
    for entry in with_parents(entries):
        done = import_entry(conn, project_id, entry, (decisions or {}).get(entry.key), user_id=user_id,
                            by_agent=by_agent)
        if done is None:
            out["skipped"] += 1
            out["skipped_keys"].append(entry.key)
            continue
        out["added"] += 1
        out["created"] += int(done[1])
    return out


def _linkable(conn, project_id: str, paper_id: str) -> bool:
    try:
        uuid.UUID(str(paper_id))
    except ValueError:
        return False
    return conn.execute("SELECT 1 FROM papers WHERE id = %s AND project_id = %s",
                        (str(paper_id), str(project_id))).fetchone() is not None


def _paper_for_entry(conn, project_id: str, entry: BibEntry, row: dict,
                     user_id: str | None) -> tuple[str, bool]:
    """The paper :func:`match` found by the entry's identifier or, as it found none, a new one."""
    meta, ident = entry_meta(entry), identifier_for(entry.fields)
    if ident and row["paper_id"]:
        return row["paper_id"], False
    paper = papers.create(conn, project_id=project_id, ident=ident, title=meta["title"], user_id=user_id)
    fill = {k: v for k, v in meta.items() if v and not paper.get(k)}
    if fill:
        papers.update(conn, paper["id"], fill)
    return str(paper["id"]), True


# Generated values: metadata (Crossref, arXiv, GROBID, typed titles) is plain text that may carry LaTeX
# (arXiv titles: ``$O(n)$``, ``\'e``, ``\&``). Inline math follows pandoc's rule (an opening ``$`` before
# a non-space, a closing one after a non-space and not before a digit), so "$5 and $10" stays text.
_MATH = re.compile(r"(?<!\\)\$(?![\s$])(?:\\.|[^$\\])*?(?<![\s\\])\$(?!\d)")
# What already is LaTeX and stays as written: a command word or a known control symbol.
_CONTROL = re.compile(r"\\(?:[A-Za-z]+|[&%$#_{}~^\\'\"`.=,;:! \-@/()\[\]])")
_TEXT_ESCAPES = {"&": r"\&", "%": r"\%", "#": r"\#", "_": r"\_", "$": r"\$",
                 "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "\\": r"\textbackslash{}"}
_MATH_ESCAPES = "&%#"  # break even inside math


def _escape_run(text: str, *, math: bool) -> str:
    out, i = [], 0
    while i < len(text):
        control = _CONTROL.match(text, i) if text[i] == "\\" else None
        if control:
            out.append(control.group(0))
            i = control.end()
            continue
        ch = text[i]
        escape = ch in _MATH_ESCAPES if math else ch in _TEXT_ESCAPES
        out.append(_TEXT_ESCAPES[ch] if escape else ch)
        i += 1
    return "".join(out)


def latex_text(value: str) -> str:
    """Plain metadata text as a BibTeX value pdflatex typesets: ``& % $ # _ ~ ^ \\`` are escaped outside
    inline math (``& % #`` inside it too); what already is LaTeX (``\\&``, ``\\'e``, ``$x_1$``) stays,
    so escaping twice changes nothing. Braces are left to :func:`balanced`."""
    out, pos = [], 0
    for m in _MATH.finditer(value or ""):
        out += [_escape_run(value[pos:m.start()], math=False), _escape_run(m.group(0), math=True)]
        pos = m.end()
    out.append(_escape_run((value or "")[pos:], math=False))
    return "".join(out)


_CROSSREF_TYPES = {"journal-article": "article", "proceedings-article": "inproceedings",
                   "book-chapter": "incollection", "book": "book", "monograph": "book"}


def _generated(m: dict, taken: set[str]) -> BibEntry:
    """The entry made from metadata; text fields escaped for LaTeX, ``doi``/``eprint`` as they are
    (styles hand them to ``\\url``/``\\doi``, which take them verbatim)."""
    key = m["bibtex_key"] or make_key(m["authors"] or [], m["year"], m["title"] or "", taken)
    bib = m.get("bib") or {}  # the lookup's type, volume, number, pages, publisher
    kind = _CROSSREF_TYPES.get(bib.get("type", ""), "article" if m["venue"] else "misc")
    inside = kind in ("inproceedings", "incollection")
    fields = {
        "author": " and ".join(latex_text(a.get("name", "")) for a in m["authors"] or []),
        "title": latex_text(m["title"] or ""),
        ("booktitle" if inside else "journal"): latex_text(m["venue"] or ""),
        "volume": latex_text(bib.get("volume", "")),
        "number": latex_text(bib.get("number", "")),
        "pages": re.sub(r"(?<=\w)-(?=\w)", "--", latex_text(bib.get("pages", ""))),
        "publisher": latex_text(bib.get("publisher", "")) if kind != "article" else "",
        "year": str(m["year"] or ""),
        "doi": m["doi"] or "",
    }
    if m["arxiv_id"]:
        fields.update(eprint=m["arxiv_id"], archiveprefix="arXiv")
    return BibEntry(key, kind, {k: v for k, v in fields.items() if v})
