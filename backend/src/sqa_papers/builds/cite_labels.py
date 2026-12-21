"""The short citation a compiled PDF prints for each cited key: ``[10]``, ``[Knu84]``, ``Smith et al., 2020``.

Wherever a paper stands beside the manuscript (a claim's evidence, the Literature list) the UI shows
this label, so a reader finds the paper in the PDF and back (docs/develop/compile.md, "Citation
labels"). LaTeX knows the label, so it is read from what the build wrote, not guessed:

- ``\\bibcite{key}{label}`` in the ``.aux`` (every BibTeX style and hand-written ``thebibliography``):
  the printed label itself;
- natbib's ``\\bibcite{key}{{number}{year}{{short authors}}{…}}`` holds both forms whatever the document
  prints, so the PDF's text decides between number and author-year;
- biblatex writes no label to the ``.aux``; its ``.bbl`` lists the entries in printed order, with
  ``labelalpha`` for alphabetic styles, and the PDF's text again decides.

``of_build`` never fails a build: what cannot be read gives no labels. The labels are stored on the
build (``project_builds.cite_labels``: key → label; NULL on builds from before migration 041, which
``auto.request_if_stale`` builds once more).
Guard: tests/test_papers_carry_the_citation_label_the_compiled_pdf_prints.py.
"""

from __future__ import annotations

import logging
import re
import unicodedata

from ..bibtex import clean_latex

log = logging.getLogger(__name__)

MAX_LABEL = 80  # a longer "label" is no short citation (a broken .aux)
# TeX's accent commands → Unicode combining marks
_ACCENTS = {"`": "\u0300", "'": "\u0301", "^": "\u0302", "~": "\u0303", "=": "\u0304", "u": "\u0306",
            ".": "\u0307", '"': "\u0308", "r": "\u030a", "H": "\u030b", "v": "\u030c", "c": "\u0327",
            "k": "\u0328"}
_ACCENTED = re.compile(r"""\\(?:([`'^~=."])\s*|([urHvck])(?:\s+|(?=\{)))"""
                       r"""(?:\{\s*\\?([A-Za-z])\s*\}|\\?([A-Za-z]))""")
_BIBCITE = re.compile(r"^\\bibcite\s*\{([^{}]+)\}", re.MULTILINE)
_ENTRY = re.compile(r"^\s*\\entry\{([^{}]+)\}\{[^{}]*\}\{([^{}]*)\}", re.MULTILINE)
_FIELD = re.compile(r"\\field\{(labelalpha|extraalpha|year|extradate)\}\{([^{}]*)\}")
_FAMILY = re.compile(r"\bfamily=\{((?:[^{}]|\{[^{}]*\})*)\}")
_NAMES = re.compile(r"\\name\{(?:author|editor)\}\{\d+\}\{[^{}]*\}\{%?(.*?)^\s*\}\s*$",
                    re.MULTILINE | re.DOTALL)


def group(text: str, at: int) -> tuple[str, int] | None:
    """The content of the brace group opening at ``text[at]`` and the position after it."""
    if at >= len(text) or text[at] != "{":
        return None
    depth, i = 0, at
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        depth += (ch == "{") - (ch == "}")
        i += 1
        if depth == 0:
            return text[at + 1:i - 1], i
    return None


def groups(text: str) -> list[str]:
    """The top-level brace groups ``text`` consists of; [] when it is anything else."""
    out, at = [], 0
    while at < len(text):
        found = group(text, at)
        if found is None:
            return []
        out.append(found[0])
        at = found[1]
    return out


def _accented(m: re.Match) -> str:
    return unicodedata.normalize("NFC", (m[3] or m[4]) + _ACCENTS[m[1] or m[2]])


def plain(tex: str) -> str:
    """A label as printed: accents as letters, no TeX commands, ties as spaces."""
    tex = _ACCENTED.sub(_accented, tex)
    return clean_latex(re.sub(r"\\(?:mbox|protect|natexlab|relax)\b\s*", "", tex).replace("~", " "))


def squeeze(text: str) -> str:
    """Letters, digits and brackets only, without accents: a PDF's text layer writes an accent as a
    character of its own and breaks lines anywhere."""
    kept = (c for c in unicodedata.normalize("NFKD", text) if c.isalnum() or c in "[]")
    return "".join(kept).casefold()


class _Entry:
    """One cited work: its place in the list, and the label parts the style may print."""

    def __init__(self, number: str, authors: str = "", year: str = "", label: str = ""):
        self.number, self.authors, self.year, self.label = number, authors, year, label

    def author_year(self) -> str:
        return ", ".join(p for p in (self.authors, self.year) if p)


def _natbib(parts: list[str]) -> _Entry:
    return _Entry(plain(parts[0]), plain(parts[2]), plain(parts[1]))


def from_aux(aux: str) -> dict[str, _Entry | str]:
    """key → the printed label, or natbib's entry (number or author-year: the PDF decides)."""
    out: dict[str, _Entry | str] = {}
    for m in _BIBCITE.finditer(aux):
        found = group(aux, m.end())
        if found is None:
            continue
        parts = groups(found[0])
        out[m.group(1)] = _natbib(parts) if len(parts) == 4 else f"[{plain(found[0])}]"
    return out


def _short_authors(entry: str) -> str:
    names = _NAMES.search(entry)
    families = [plain(f) for f in _FAMILY.findall(names.group(1))] if names else []
    if len(families) > 2:
        return f"{families[0]} et al."
    return " and ".join(families)


def _letter(value: str | None) -> str:
    """biblatex's ``extraalpha``/``extradate`` counter as it prints (1 → a)."""
    return chr(ord("a") + int(value) - 1) if value and value.isdigit() and 1 <= int(value) <= 26 else ""


def from_bbl(bbl: str) -> dict[str, _Entry | str]:
    """biblatex's entries of the first reference section, numbered in the list's order. An entry
    with ``skiplab`` (``dataonly`` sets it) prints no label and takes no number; ``skipbib`` takes one."""
    if "\\datalist" not in bbl:
        return {}
    first = bbl.split("\\enddatalist", 1)[0]
    found = list(_ENTRY.finditer(first))
    out: dict[str, _Entry | str] = {}
    number = 0
    for m, following in zip(found, [*found[1:], None], strict=True):
        if "skiplab=true" in m.group(2):
            continue
        number += 1
        body = first[m.end():following.start() if following else len(first)]
        fields = dict(_FIELD.findall(body))
        alpha = fields.get("labelalpha", "")
        out[m.group(1)] = _Entry(str(number), _short_authors(body),
                                 fields.get("year", "") + _letter(fields.get("extradate")),
                                 plain(alpha) + _letter(fields.get("extraalpha")) if alpha else "")
    return out


def _prints_author_year(entries: list[_Entry], text: str) -> bool:
    """Whether the PDF cites by author and year: "Smith et al. (2020)" stands in it for some entry, and
    the list is not numbered in brackets."""
    numbered = sum(f"[{e.number}]" in text for e in entries)
    if numbered * 2 > len(entries):
        return False
    first = (squeeze(re.split(r" and | et al", e.authors)[0]) for e in entries)
    return any(e.year and a and re.search(re.escape(a) + r"[^\[\]]{0,40}\[?" + re.escape(e.year), text)
               for e, a in zip(entries, first, strict=True))


def resolve(found: dict[str, _Entry | str], text: str) -> dict[str, str]:
    """key → label, the open entries as the PDF's ``text`` prints them."""
    entries = [e for e in found.values() if isinstance(e, _Entry)]
    by_year = bool(entries) and not entries[0].label and _prints_author_year(entries, squeeze(text))
    out = {}
    for key, e in found.items():
        if isinstance(e, _Entry):
            label = f"[{e.label}]" if e.label else (by_year and e.author_year()) or f"[{e.number}]"
        else:
            label = e
        if label != "[]" and len(label) <= MAX_LABEL:
            out[key] = label
    return out


def _pdf_text(pdf: bytes) -> str:
    from ..pdf import open_pdf

    with open_pdf(pdf) as doc:
        return "\n".join(page.text() for page in doc.pages())


def of_build(outputs: dict[str, bytes]) -> dict[str, str]:
    """The labels of a finished build's PDF, from the compile service's outputs ({} without a PDF)."""
    if "output.pdf" not in outputs:
        return {}
    try:
        found = from_aux(outputs.get("output.aux", b"").decode("utf-8", "replace")) \
            or from_bbl(outputs.get("output.bbl", b"").decode("utf-8", "replace"))
        undecided = any(isinstance(e, _Entry) and not e.label for e in found.values())
        return resolve(found, _pdf_text(outputs["output.pdf"]) if undecided else "")
    except Exception:  # noqa: BLE001 - a label nobody can read must not lose the build
        log.exception("citation labels of a build could not be read")
        return {}


def for_project(conn, project_id: str, main_path: str | None = None) -> dict:
    """``{build, labels: {key: label}, papers: {paper id: [keys]}}``: the labels of the newest build with
    a PDF of ``main_path`` (default: the project's main file) and the keys of each project paper;
    ``build`` is None while no such build has its labels."""
    row = conn.execute(
        "SELECT b.number, b.cite_labels FROM project_builds b JOIN projects p ON p.id = b.project_id "
        "WHERE b.project_id = %s AND b.main_path = coalesce(%s, p.main_path) AND b.pdf_sha256 IS NOT NULL "
        "ORDER BY b.number DESC LIMIT 1", (str(project_id), main_path)).fetchone()
    known = row is not None and row["cite_labels"] is not None
    papers: dict[str, list[str]] = {}
    for r in conn.execute("SELECT paper_id, key FROM project_bib_keys WHERE project_id = %s "
                          "AND paper_id IS NOT NULL ORDER BY key", (str(project_id),)).fetchall():
        papers.setdefault(str(r["paper_id"]), []).append(r["key"])
    return {"build": row["number"] if known else None, "labels": row["cite_labels"] if known else {},
            "papers": papers}


def of_papers(conn, project_id: str) -> dict[str, str]:
    """paper id → the label the project's PDF cites it by (papers it does not cite are left out)."""
    found = for_project(conn, project_id)
    out = {}
    for paper_id, keys in found["papers"].items():
        label = next((found["labels"][k] for k in keys if k in found["labels"]), None)
        if label:
            out[paper_id] = label
    return out
