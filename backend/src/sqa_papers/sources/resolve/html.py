"""``html``: one self-contained UTF-8 HTML document up to 5 MB (an agent's artefact or an upload).

The document is parsed with ``lxml.html`` (BSD; libxml2's HTML parser, no network, nothing executed)
and reduced to its **static text**: what the page says before any of its scripts run. ``script``,
``style``, ``template``, ``noscript``, ``head``, ``iframe``, ``object`` and ``embed`` are dropped;
blocks become line breaks, table cells are joined with `` | ``, other whitespace collapses. That text
is the truth the checker judges and the viewer's *Elements* list shows (ADR 2 §3, §6, §9).

**Citable elements** (selector ``el:<key>``):

- every element with an ``id`` that an address can carry (``[A-Za-z][\\w:.-]*``, first occurrence),
  key = the id;
- every other ``h1``–``h6``, ``p``, ``li``, ``blockquote``, ``pre``, ``figure``, ``figcaption``,
  ``table``, ``caption``, ``tr``, ``dt``, ``dd`` and ``summary`` with text gets a generated key
  ``<tag>.<n>`` (the n-th such tag in document order; a clash with a real id appends ``-g``).

An element's text is a slice ``[start, end)`` of the document text, so the elements of a version are
stored as offsets (``text_layer``: ``{id, tag, start, end, generated?}``). An id element without
static text (a chart a script fills) stays citable, but the checker answers ``cannot_judge`` for it.
The span hash is over the element's text with whitespace collapsed.

**Following** a new version: an id follows to the same id; a generated key follows through a sequence
match of the generated elements (tag and text) of both versions, like lines in code: unchanged
elements map, a replaced run of the same length maps pairwise (same tag), so an element whose text
changed in place shows ``changed``. An id that is gone, or a generated element that does not map, is
lost.

**External references** (``src``/``href``/``srcset``/… to ``http(s)://`` or ``//``, CSS ``@import``
and ``url(…)``, a meta refresh) are listed for whoever publishes the page: the viewer shows it in a
sandboxed frame without network, so they are blocked at view time.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache

import lxml.html
from lxml import etree

from ...access.common import AccessError
from .. import address
from . import Prepared, Resolver, Span, Unit, register, sha
from .lines import decode_text

MAX_BYTES = 5 * 1024 * 1024
MAX_ELEMENTS = 10_000
MAX_REFS = 50
MAX_TITLE = 200
DROPPED = ("script", "style", "template", "noscript", "head", "iframe", "object", "embed")
BLOCKS = frozenset({
    "address", "article", "aside", "blockquote", "body", "br", "caption", "dd", "details", "dialog", "div",
    "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6",
    "header", "hr", "html", "legend", "li", "main", "nav", "ol", "option", "p", "pre", "section",
    "summary", "table", "tbody", "tfoot", "thead", "tr", "ul"})
CELLS = frozenset({"td", "th"})
PRE = frozenset({"pre", "textarea", "listing", "plaintext"})
GENERATED = ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "pre", "figure", "figcaption",
             "table", "caption", "tr", "dt", "dd", "summary")
SCRIPT_RENDERED = "no static text: text the page's scripts render is not judged"
BLOCKED = ("External references are blocked at view time: the page is shown in a sandboxed frame "
           "without network access, so embed images, styles and fonts as data: URLs.")

_NONE, _SPACE, _CELL, _BREAK = 0, 1, 2, 3
_SEPARATORS = ("", " ", " | ", "\n")
_REF_ATTRS = ("src", "href", "srcset", "poster", "data", "action", "formaction", "background", "cite",
              "longdesc", "manifest", "ping", "xlink:href")
# Possessive runs: linear on "url(" + spaces (``\s*['"]?\s*`` tried every split of the run).
_CSS_URL = re.compile(r"url\(\s*+['\"]?+\s*+([^'\")\s]+)", re.IGNORECASE)
_CSS_IMPORT = re.compile(r"@import\s+['\"]\s*([^'\"]+)", re.IGNORECASE)
_REFRESH = re.compile(r"url\s*=\s*['\"]?([^'\"\s;]+)", re.IGNORECASE)
_REMOTE = re.compile(r"\s*(?:https?:)?//", re.IGNORECASE)


@dataclass(frozen=True)
class Element:
    key: str
    tag: str
    start: int
    end: int
    generated: bool


@dataclass(frozen=True)
class Extract:
    """The static reading of one document: its text, citable elements, title and references."""

    text: str
    elements: tuple[Element, ...]
    title: str
    refs: tuple[dict, ...]
    ref_count: int
    scripts: int
    truncated: bool
    by_key: dict[str, Element] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "by_key", {e.key: e for e in self.elements})

    def element_text(self, el: Element) -> str:
        return self.text[el.start:el.end]


def citable_id(value: str | None) -> str | None:
    """The id as an address can carry it (``el:<id>``), or None."""
    value = (value or "").strip()
    return value if value and address._ELEMENT.fullmatch(f"el:{value}") else None


# ── parsing ─────────────────────────────────────────────────────────────────────────────


def parse(text: str):
    """The document tree (comments and processing instructions removed); 422 when there is none."""
    parser = lxml.html.HTMLParser(encoding="utf-8", remove_comments=True, remove_pis=True, no_network=True)
    try:
        return lxml.html.document_fromstring(text.encode("utf-8"), parser=parser)
    except (etree.ParserError, ValueError) as exc:
        raise AccessError("the HTML document is empty or cannot be parsed", "invalid", 422) from exc


def _remote(url: str) -> bool:
    return bool(_REMOTE.match(url or ""))


def _attr_urls(attr: str, value: str) -> list[str]:
    if attr == "srcset":
        return [part.strip().split(" ")[0] for part in value.split(",") if part.strip()]
    if attr == "ping":
        return value.split()
    return [value]


def references(doc) -> tuple[list[dict], int]:
    """External references (``{element, attribute, url}``, at most ``MAX_REFS``) and their count."""
    found: dict[tuple[str, str], dict] = {}

    def add(tag: str, attr: str, url: str) -> None:
        url = url.strip()
        if _remote(url):
            found.setdefault((attr, url), {"element": tag, "attribute": attr, "url": url[:500]})

    for el in doc.iter():
        if not isinstance(el.tag, str):
            continue
        for attr in _REF_ATTRS:
            for url in _attr_urls(attr, el.get(attr) or ""):
                add(el.tag, attr, url)
        css = (el.get("style") or "") + ("\n" + (el.text or "") if el.tag == "style" else "")
        for pattern, what in ((_CSS_URL, "css url()"), (_CSS_IMPORT, "css @import")):
            for url in pattern.findall(css):
                add(el.tag, what, url)
        if el.tag == "meta" and (el.get("http-equiv") or "").lower() == "refresh":
            for url in _REFRESH.findall(el.get("content") or ""):
                add("meta", "refresh", url)
    refs = list(found.values())
    return refs[:MAX_REFS], len(refs)


# ── static text ─────────────────────────────────────────────────────────────────────────


class _Writer:
    """Writes the static text word by word and records each open element's first and last offset."""

    def __init__(self) -> None:
        self.parts: list[str] = []
        self.pos = 0
        self.pending = _NONE
        self.waiting: list[int] = []
        self.starts: dict[int, int] = {}

    def gap(self, level: int) -> None:
        self.pending = max(self.pending, level)

    def write(self, text: str | None, pre: bool) -> None:
        if not text:
            return
        rows = text.replace("\r\n", "\n").split("\n") if pre else [text]
        for i, row in enumerate(rows):
            if i:
                self.gap(_BREAK)
            if row[:1].isspace():
                self.gap(_SPACE)
            for n, word in enumerate(row.split()):
                if n:
                    self.gap(_SPACE)
                self._word(word)
            if row[-1:].isspace():
                self.gap(_SPACE)

    def _word(self, word: str) -> None:
        if self.pos and self.pending:
            sep = _SEPARATORS[self.pending]
            self.parts.append(sep)
            self.pos += len(sep)
        self.pending = _NONE
        for slot in self.waiting:
            self.starts[slot] = self.pos
        self.waiting.clear()
        self.parts.append(word)
        self.pos += len(word)


class _Walk:
    """One pass over the cleaned tree: text, elements (ids and generated keys) in document order."""

    def __init__(self, ids: set[str]) -> None:
        self.out = _Writer()
        self.ids, self.seen = ids, set()
        self.counters: dict[str, int] = {}
        self.slots: dict[int, tuple[str, str, bool]] = {}
        self.ends: dict[int, int] = {}
        self.stack: list[int | None] = []  # per open element its slot (start/end events nest)
        self.pre = 0
        self.truncated = False

    def _key(self, el) -> tuple[str, bool] | None:
        own = citable_id(el.get("id"))
        if own and own not in self.seen:
            self.seen.add(own)
            return own, False
        if el.tag not in GENERATED:
            return None
        self.counters[el.tag] = self.counters.get(el.tag, 0) + 1
        key = f"{el.tag}.{self.counters[el.tag]}"
        while key in self.ids:
            key += "-g"
        return key, True

    def start(self, el) -> None:
        tag = el.tag
        self.out.gap(_BREAK if tag in BLOCKS else _CELL if tag in CELLS else _NONE)
        found, slot = self._key(el), None
        if found and len(self.slots) < MAX_ELEMENTS:
            slot = len(self.slots)
            self.slots[slot] = (found[0], tag, found[1])
            self.out.waiting.append(slot)
        elif found:
            self.truncated = True
        self.stack.append(slot)
        self.pre += tag in PRE
        self.out.write(el.text, self.pre > 0)

    def end(self, el) -> None:
        self.pre -= el.tag in PRE
        slot = self.stack.pop()
        if slot is not None:
            if slot in self.out.waiting:
                self.out.waiting.remove(slot)
            self.ends[slot] = self.out.pos
        if el.tag in BLOCKS:
            self.out.gap(_BREAK)
        self.out.write(el.tail, self.pre > 0)

    def elements(self) -> tuple[Element, ...]:
        out = []
        for slot, (key, tag, generated) in self.slots.items():
            start = self.out.starts.get(slot)
            if start is None and generated:
                continue  # a generated element without text is nothing to cite
            end = self.ends.get(slot, self.out.pos)
            start = end if start is None else start
            out.append(Element(key, tag, start, end, generated))
        return tuple(out)


@lru_cache(maxsize=8)
def extract(text: str) -> Extract:
    """The static reading of a document (cached by its text: versions never change)."""
    doc = parse(text)
    title = " ".join((doc.findtext(".//title") or "").split())[:MAX_TITLE]
    refs, ref_count = references(doc)
    scripts = len(doc.xpath("//script"))
    ids = {str(v).strip() for v in doc.xpath("//@id")}
    for el in doc.xpath("|".join(f"//{tag}" for tag in DROPPED)):
        if el.getparent() is not None:
            el.drop_tree()
    walk = _Walk(ids)
    for event, el in etree.iterwalk(doc, events=("start", "end")):
        if not isinstance(el.tag, str):
            if event == "end":
                walk.out.write(el.tail, walk.pre > 0)
            continue
        (walk.start if event == "start" else walk.end)(el)
    return Extract("".join(walk.out.parts), walk.elements(), title, tuple(refs), ref_count, scripts,
                   walk.truncated)


def extract_version(sha256: str) -> Extract:
    from ..model import text_of

    return extract(text_of(sha256))


@lru_cache(maxsize=16)
def _generated_map(old_sha: str, new_sha: str) -> dict[str, str]:
    """Generated key in the old version → its key in the new one (see the module doc)."""
    old, new = extract_version(old_sha), extract_version(new_sha)
    a = [e for e in old.elements if e.generated]
    b = [e for e in new.elements if e.generated]
    seq_a = [(e.tag, sha(" ".join(old.element_text(e).split()))) for e in a]
    seq_b = [(e.tag, sha(" ".join(new.element_text(e).split()))) for e in b]
    out: dict[str, str] = {}
    for op, i1, i2, j1, j2 in SequenceMatcher(None, seq_a, seq_b, autojunk=False).get_opcodes():
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            out.update({a[i1 + k].key: b[j1 + k].key for k in range(i2 - i1)
                        if a[i1 + k].tag == b[j1 + k].tag})
    return out


# ── the resolver ────────────────────────────────────────────────────────────────────────


def element_entry(ex: Extract, el: Element, *, with_text: bool = True, max_chars: int = 1000) -> dict:
    """One row of an *Elements* list: key, selector, tag, generated, chars and (capped) static text."""
    text = ex.element_text(el)
    out = {"key": el.key, "selector": f"el:{el.key}", "tag": el.tag, "generated": el.generated,
           "chars": len(text)}
    if with_text:
        out.update(text=text[:max_chars], truncated=len(text) > max_chars)
    return out


class HtmlResolver(Resolver):
    kind = "html"
    selectors = ("element",)
    max_bytes = MAX_BYTES
    extensions = (".html", ".htm")
    empty_reason = SCRIPT_RENDERED

    def prepare(self, data: bytes, name: str) -> Prepared:
        text = decode_text(data, name or "html", self.max_bytes)
        ex = extract(text)
        layer = [{"id": e.key, "tag": e.tag, "start": e.start, "end": e.end,
                  **({"generated": True} if e.generated else {})} for e in ex.elements]
        meta = {"title": ex.title, "chars": len(ex.text), "elements": len(ex.elements),
                "ids": sum(not e.generated for e in ex.elements), "scripts": ex.scripts,
                "external_refs": ex.ref_count, "elements_truncated": ex.truncated}
        return Prepared("text/html; charset=utf-8", "html", meta, layer)

    def resolve(self, version, selector: str) -> Span:
        parsed = self.check_selector(selector)
        ex = extract_version(version.sha256)
        if parsed["kind"] == "whole":
            return Span("", ex.text, {"kind": "document", "chars": len(ex.text)},
                        sha(" ".join(ex.text.split())), "whole page")
        el = ex.by_key.get(parsed["id"])
        if el is None:
            raise AccessError(f"el:{parsed['id']} is not a citable element of this version "
                              "(see the source's elements)", "invalid", 422)
        text = ex.element_text(el)
        locator = {"kind": "element", "id": el.key, "tag": el.tag, "generated": el.generated,
                   "start": el.start, "end": el.end}
        return Span(f"el:{el.key}", text, locator, sha(" ".join(text.split())), f"el:{el.key}")

    def follow(self, old, new, selector: str) -> str | None:
        parsed = self.check_selector(selector)
        if parsed["kind"] == "whole":
            return ""
        el = extract_version(old.sha256).by_key.get(parsed["id"])
        if el is None:
            return None
        if not el.generated:
            found = extract_version(new.sha256).by_key.get(el.key)
            return f"el:{el.key}" if found is not None and not found.generated else None
        key = _generated_map(old.sha256, new.sha256).get(el.key)
        return f"el:{key}" if key else None

    def pieces(self, span: Span) -> list[dict]:
        """The static text line by line (what capped excerpts count and cut)."""
        return [{"no": n, "text": t} for n, t in enumerate(span.text.split("\n"), 1)] if span.text else []

    def search_units(self, version) -> Iterator[Unit]:
        """Every citable element's static text, with its span (elements nest: the search keeps the
        innermost element that matches)."""
        ex = extract_version(version.sha256)
        for el in ex.elements:
            yield Unit(f"el:{el.key}", "element", ex.element_text(el), (el.start, el.end))

    def report(self, data: bytes) -> dict:
        """For whoever published the page: what is blocked at view time and what can be cited."""
        ex = extract(decode_text(data, "html", self.max_bytes))
        return {"external_refs": list(ex.refs), "external_ref_count": ex.ref_count,
                "blocked": BLOCKED if ex.ref_count else None, "scripts": ex.scripts,
                "element_count": len(ex.elements), "elements_truncated": ex.truncated,
                "elements": [element_entry(ex, e, max_chars=120) for e in ex.elements[:200]]}

    def extras(self, version, *, whole: bool) -> dict:
        """``read_source``: the elements (with their static text only when the source comes whole)."""
        ex = extract_version(version.sha256)
        return {"elements": [element_entry(ex, e, with_text=whole, max_chars=300) for e in ex.elements],
                "elements_truncated": ex.truncated}


register(HtmlResolver())
