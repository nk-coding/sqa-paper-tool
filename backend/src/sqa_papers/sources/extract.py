"""The text layer of a fetched web page (ADR 2 §3): the truth the viewer shows and the checker judges.

Fetched HTML is **never rendered as HTML**: :func:`html_blocks` parses it with ``lxml.html`` (BSD, a
dependency already; nothing is executed or loaded, no network), takes the main content (``<main>``,
else the largest ``<article>``, else ``[role=main]``, else ``<body>``), drops scripts, styles,
navigation, forms, embedded media and hidden elements, and cuts the rest into blocks: headings, paragraphs,
list items, table rows (cells joined with `` | ``), preformatted text (line breaks kept). Plain text and
Markdown are cut at blank lines (Markdown ATX/setext headings become headings, fenced code one block),
CSV into one block per line, JSON pretty-printed and one block per line.

The layer (``source_versions.text_layer``) is a list of blocks
``{key: "p:<n>", start, end, text, level?, sentences: [[start, end], …]}``: ``level`` 1–6 marks a
heading; offsets are code points in the layer's text, the blocks joined by a blank line. Sentences are
cut as in papers (after ``.!?`` before an upper-case letter or bracket) and numbered across the page
(``s:<n>``); a heading opens section ``sec:<n>`` (numbered in order), which runs to the next heading of
the same or a higher level.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from functools import cached_property

from lxml import etree
from lxml import html as lxml_html

SEP = "\n\n"
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\[])")  # as ingest.textlayer.split_sentences
_DROP = ("script", "style", "noscript", "template", "svg", "math", "canvas", "iframe", "object", "embed",
         "video", "audio", "picture", "img", "nav", "aside", "footer", "form", "button", "select",
         "input", "textarea", "dialog", "head", "link", "meta")
_BLOCK = frozenset(("p", "div", "section", "article", "main", "header", "ul", "ol", "li", "dl", "dt", "dd",
                    "blockquote", "figure", "figcaption", "table", "thead", "tbody", "tfoot", "caption",
                    "address", "details", "summary", "center", "body", "hr", "hgroup"))
_HEADINGS = {f"h{n}": n for n in range(1, 7)}
_ATX = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*)$")  # closing #s by rstrip: (.*?)[ \t#]*$ was quadratic
_FENCE = re.compile(r"^ {0,3}(```|~~~)")
_SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_BLANK_LINES = re.compile(r"\n(?:[ \t]*\n)+")


@dataclass(frozen=True)
class Block:
    text: str
    level: int = 0  # 1–6: a heading


def _flat(text: str) -> str:
    return " ".join(text.split())


# ── HTML ────────────────────────────────────────────────────────────────────────────────────────

class _Walker:
    def __init__(self) -> None:
        self.blocks: list[Block] = []
        self.buf: list[str] = []

    def flush(self) -> None:
        text = _flat("".join(self.buf))
        self.buf = []
        if text:
            self.blocks.append(Block(text))

    def walk(self, el) -> None:
        tag = el.tag if isinstance(el.tag, str) else ""
        if tag in _HEADINGS or tag in ("pre", "tr"):
            self.flush()
            self._leaf(el, tag)
            return
        block = tag in _BLOCK
        if block:
            self.flush()
        if tag == "br":
            self.buf.append(" ")
        self.buf.append(el.text or "")
        for child in el:
            self.walk(child)
            self.buf.append(child.tail or "")
        if block:
            self.flush()

    def _leaf(self, el, tag: str) -> None:
        if tag == "pre":
            lines = [line.rstrip() for line in el.text_content().split("\n")]
            text = "\n".join(lines).strip("\n")
            level = 0
        elif tag == "tr":
            cells = [_flat(c.text_content()) for c in el if isinstance(c.tag, str) and c.tag in ("td", "th")]
            text = " | ".join(cells) if any(cells) else ""
            level = 0
        else:
            text, level = _flat(el.text_content()), _HEADINGS[tag]
        if text.strip():
            self.blocks.append(Block(text, level))


def _hidden(el) -> bool:
    return el.get("hidden") is not None or (el.get("aria-hidden") or "").lower() == "true"


def _main(doc):
    found = doc.xpath("//main") or []
    if found:
        return found[0]
    articles = doc.xpath("//article")
    if articles:
        return max(articles, key=lambda a: len(a.text_content()))
    found = doc.xpath("//*[@role='main']") or doc.xpath("//body")
    return found[0] if found else doc


def html_blocks(data: bytes, charset: str | None = None) -> tuple[str, list[Block]]:
    """(title, blocks) of an HTML page; nothing is loaded, run or rendered."""
    parser = lxml_html.HTMLParser(encoding=charset or None, remove_comments=True, remove_pis=True,
                                  no_network=True)
    try:
        doc = lxml_html.document_fromstring(data, parser=parser)
    except (etree.ParserError, ValueError, LookupError):
        return "", []
    title = _flat(" ".join(doc.xpath("//title//text()")))[:200]
    for el in list(doc.iter()):
        if isinstance(el.tag, str) and (el.tag in _DROP or _hidden(el)) and el.getparent() is not None:
            el.drop_tree()
    walker = _Walker()
    walker.walk(_main(doc))
    walker.flush()
    if not title:
        title = next((b.text for b in walker.blocks if b.level == 1), "")[:200]
    return title, walker.blocks


# ── text formats ───────────────────────────────────────────────────────────────────────────────

def _paragraphs(lines: list[str]) -> list[Block]:
    out, cur = [], []
    for line in [*lines, ""]:
        if line.strip():
            cur.append(line.rstrip())
        elif cur:
            out.append(Block("\n".join(cur).strip()))
            cur = []
    return out


def markdown_blocks(text: str) -> tuple[str, list[Block]]:
    blocks: list[Block] = []
    pending: list[str] = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if fence := _FENCE.match(line):
            blocks += _paragraphs(pending)
            pending, j = [], i + 1
            while j < len(lines) and not lines[j].lstrip().startswith(fence.group(1)):
                j += 1
            code = "\n".join(lines[i + 1:j]).strip("\n")
            blocks += [Block(code)] if code.strip() else []
            i = j + 1
            continue
        heading = _ATX.match(line)
        if heading is None and len(pending) == 1 and _SETEXT.match(line) and pending[0].strip():
            heading_text, level = pending.pop().strip(), 1 if line.strip()[0] == "=" else 2
            blocks.append(Block(_flat(heading_text), level))
        elif heading is not None:
            blocks += _paragraphs(pending)
            pending = []
            title = heading.group(2).rstrip(" \t#")
            if title.strip():
                blocks.append(Block(_flat(title), len(heading.group(1))))
        elif line.strip():
            pending.append(line)
        else:
            blocks += _paragraphs(pending)
            pending = []
        i += 1
    blocks += _paragraphs(pending)
    return next((b.text for b in blocks if b.level), ""), blocks


def _lines_blocks(text: str) -> list[Block]:
    return [Block(line.rstrip()) for line in text.replace("\r\n", "\n").split("\n") if line.strip()]


def json_blocks(text: str) -> list[Block]:
    try:
        pretty = json.dumps(json.loads(text), indent=2, ensure_ascii=False)
    except (ValueError, RecursionError):
        return _paragraphs(text.replace("\r\n", "\n").split("\n"))
    return _lines_blocks(pretty)


def csv_blocks(text: str) -> list[Block]:
    """One block per record (quoted line breaks stay inside their record)."""
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error:
        return _lines_blocks(text)
    return [Block(", ".join(r)) for r in rows if any(c.strip() for c in r)]


def decode(data: bytes, charset: str | None) -> str:
    for encoding in (charset, "utf-8-sig"):
        if encoding:
            try:
                return data.decode(encoding)
            except (LookupError, UnicodeDecodeError):
                continue
    return data.decode("utf-8", "replace")


def blocks_of(data: bytes, fmt: str, charset: str | None = None) -> tuple[str, list[Block]]:
    """(title, blocks) of a fetched body in ``fmt`` (html, markdown, text, csv, json)."""
    if fmt == "html":
        return html_blocks(data, charset)
    text = decode(data, charset).replace("\x00", "")
    if fmt == "markdown":
        return markdown_blocks(text)
    if fmt == "csv":
        return "", csv_blocks(text)
    if fmt == "json":
        return "", json_blocks(text)
    return "", _paragraphs(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))


# ── the layer ──────────────────────────────────────────────────────────────────────────────────

def sentence_cuts(text: str) -> list[tuple[int, int]]:
    """(start, end) of each sentence of a block (offsets inside the block)."""
    out, at = [], 0
    for m in _SENTENCE_END.finditer(text):
        if text[at:m.start()].strip():
            out.append((at, m.start()))
        at = m.end()
    if text[at:].strip():
        out.append((at, len(text.rstrip())))
    return out or [(0, len(text))]


def build(blocks: list[Block]) -> list[dict]:
    """The stored layer (see the module doc)."""
    units, at = [], 0
    for n, b in enumerate(blocks, 1):
        text = _BLANK_LINES.sub("\n", b.text)  # a blank line only ever separates blocks
        unit = {"key": f"p:{n}", "start": at, "end": at + len(text), "text": text,
                "sentences": [[at + s, at + e] for s, e in sentence_cuts(text)]}
        if b.level:
            unit["level"] = b.level
        units.append(unit)
        at += len(text) + len(SEP)
    return units


class Layer:
    """Read access to a stored layer: the text, blocks, sentences and sections with their offsets."""

    def __init__(self, units: list[dict]) -> None:
        self.blocks = list(units or [])

    @cached_property
    def text(self) -> str:
        return SEP.join(b["text"] for b in self.blocks)

    @cached_property
    def sentences(self) -> list[tuple[int, int, int]]:
        """(start, end, block number) of every sentence, numbered from 1 in order."""
        return [(s, e, n) for n, b in enumerate(self.blocks, 1) for s, e in b["sentences"]]

    @cached_property
    def sections(self) -> list[tuple[int, int]]:
        """(first block, last block) of every section: a heading up to the next one of its level or higher."""
        heads = [(n, b["level"]) for n, b in enumerate(self.blocks, 1) if b.get("level")]
        out = []
        for i, (n, level) in enumerate(heads):
            end = next((m - 1 for m, lv in heads[i + 1:] if lv <= level), len(self.blocks))
            out.append((n, end))
        return out

    def sentence_range(self, first_block: int, last_block: int) -> tuple[int, int]:
        """1-based numbers of the first and last sentence inside the blocks."""
        nos = [i for i, (_s, _e, n) in enumerate(self.sentences, 1) if first_block <= n <= last_block]
        return (nos[0], nos[-1]) if nos else (0, 0)

    def block_at(self, offset: int) -> int:
        """The first block a match starting at ``offset`` touches."""
        return next((n for n, b in enumerate(self.blocks, 1) if offset < b["end"]), len(self.blocks))
