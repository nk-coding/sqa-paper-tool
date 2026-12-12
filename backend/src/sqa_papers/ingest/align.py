"""Merge GROBID, Docling and text-layer output into one item list.

GROBID is the backbone (sections, sentences with coordinates, references, citation
links). Docling refines figure/table boxes, adds table cell structure and formula LaTeX,
contributes figures/tables GROBID missed, and supplies OCR text for scanned pages.
Without GROBID, the PDF's own text layer (``textlayer``) gives paragraphs and sentences.

Heading levels come from section numbering, not from the extractors: GROBID emits flat ``<div>``s
and Docling reports every heading as level 1. ``3`` → 1, ``3.2.1`` → 3, ``A`` → 1, ``A.1`` → 2;
a numbered section's parent is the section numbered with its prefix. Unnumbered headings keep
what the structure gave them (TEI nesting, else level 1). The level is stored as
``data["level"]`` on section items.
"""

from __future__ import annotations

import re

from .docling_extract import DoclingBlock, DoclingResult
from .grobid import TeiResult
from .model import Item, Link, iou, overlap_ratio
from .textlayer import split_sentences

MATCH_IOU = 0.15
_NUMBER = re.compile(r"(?:\d+|[A-Z])(?:\.\d+)*")
# A number at the start of a heading text: "3.2 Method", "4. Results", "A.1 Proofs" (a lone
# capital is only taken from GROBID's ``n`` attribute: "A Study of ..." is not appendix A).
_LEADING_NUMBER = re.compile(r"\s*((?:\d+|[A-Z](?=\.\d))(?:\.\d+)*)\.?\s+\S")
_SYNTHETIC = ("sec:abstract", "sec:references")


def section_number(item: Item) -> str | None:
    """The numbering of a section item: GROBID's ``n`` (the label is ``"<n> <title>"``), else a
    number leading its text; None when unnumbered."""
    label, text = (item.label or "").strip(), (item.text or "").strip()
    if label and text and label != text and label.endswith(text):
        number = label[: -len(text)].strip().rstrip(".")
        if _NUMBER.fullmatch(number):
            return number
    return heading_number(text)


def heading_number(text: str) -> str | None:
    match = _LEADING_NUMBER.match(text or "")
    return match.group(1) if match else None


def heading_level(number: str | None, fallback: int | None = None) -> int:
    """``3`` → 1, ``3.2.1`` → 3, ``A.1`` → 2; ``fallback`` (or 1) when unnumbered."""
    return number.count(".") + 1 if number else (fallback or 1)


def assign_section_levels(items: list[Item]) -> None:
    """Set ``data["level"]`` on every section and re-parent numbered sections under their prefix."""
    by_key = {i.key: i for i in items}
    by_number: dict[str, Item] = {}
    for item in items:
        if item.kind != "section":
            continue
        number = None if item.key in _SYNTHETIC else section_number(item)
        parent = by_key.get(item.parent_key or "")
        if number is None:
            nested = (parent.data or {}).get("level") if parent and parent.kind == "section" else None
            level = (nested + 1) if nested else 1
        else:
            level = heading_level(number)
            prefix = by_number.get(number.rpartition(".")[0]) if "." in number else None
            if prefix is not None:
                item.parent_key = prefix.key
            by_number.setdefault(number, item)
        item.data = {**(item.data or {}), "level": level}


def _num_key(value: str | None) -> str | None:
    return re.sub(r"[^\w.]", "", value) if value else None


def _best_match(block: DoclingBlock, candidates: list[Item]) -> Item | None:
    """TEI item for a Docling block: same number wins, else best box overlap on the page."""
    for item in candidates:
        if block.number and item.key.split(":", 1)[1].split("-")[0] == _num_key(block.number):
            return item
    best, best_score = None, 0.0
    for item in candidates:
        if item.page != block.page or not item.rects:
            continue
        box = item.bbox()
        score = max(iou(box, block.bbox), overlap_ratio(block.bbox, box) * 0.5)
        if score > best_score:
            best, best_score = item, score
    return best if best_score >= MATCH_IOU else None


class _Merger:
    def __init__(self, items: list[Item], links: list[Link]) -> None:
        self.items = items
        self.links = links
        self.keys = {i.key for i in items}
        self.by_key = {i.key: i for i in items}

    def free_key(self, prefix: str, number: str | None) -> str:
        n = _num_key(number)
        if n and f"{prefix}:{n}" not in self.keys:
            return f"{prefix}:{n}"
        i = 1
        while f"{prefix}:{i}" in self.keys:
            i += 1
        return f"{prefix}:{i}"

    def add(self, item: Item) -> Item:
        self.keys.add(item.key)
        self.by_key[item.key] = item
        self.items.append(item)
        return item

    def section_at(self, page: int) -> str | None:
        """Section of the last sentence on or before `page` (for items Docling adds)."""
        current = None
        for item in self.items:
            if item.kind == "sentence" and item.page is not None and item.page <= page:
                current = item.section_key
        return current

    def visual(self, block: DoclingBlock, kind: str, prefix: str, noun: str) -> None:
        candidates = [i for i in self.items if i.kind == kind]
        match = _best_match(block, candidates)
        if match is not None:
            match.rects = [block.bbox]
            match.page = block.page
            match.data = dict(match.data or {})
            if block.rows:
                match.data["rows"] = block.rows
            if block.caption and not match.text:
                match.text = block.caption
            return
        key = self.free_key(prefix, block.number)
        section = self.section_at(block.page)
        item = self.add(Item(key=key, kind=kind, text=block.caption, label=f"{noun} {key.split(':')[1]}",
                             page=block.page, rects=[block.bbox], section_key=section, parent_key=section,
                             data={"rows": block.rows} if block.rows else {}))
        if block.caption:
            cap = self.add(Item(key=f"cap:{key}", kind="caption", text=block.caption, label=item.label,
                                page=block.page, parent_key=key, section_key=section))
            self.links.append(Link(cap.key, key, "caption_of"))

    def equation(self, block: DoclingBlock) -> None:
        candidates = [i for i in self.items if i.kind == "equation"]
        match = _best_match(block, candidates)
        if match is not None:
            if block.latex:  # formula enrichment is opt-in; never erase what GROBID gave
                match.data = {**(match.data or {}), "latex": block.latex}
            match.rects = [block.bbox]
            return
        key = self.free_key("eq", None)
        self.add(Item(key=key, kind="equation", text=block.text, label=f"Equation {key.split(':')[1]}",
                      page=block.page, rects=[block.bbox], data={"latex": block.latex},
                      section_key=self.section_at(block.page)))

    def ocr_text(self, blocks: list[DoclingBlock]) -> None:
        n_par = sum(1 for i in self.items if i.kind == "paragraph")
        n_sent = sum(1 for i in self.items if i.kind == "sentence")
        for block in blocks:
            n_par += 1
            par = self.add(Item(key=f"p:{n_par}", kind="paragraph", text=block.text, page=block.page,
                                rects=[block.bbox], data={"ocr": True}))
            for sentence in split_sentences(block.text):
                n_sent += 1
                self.add(Item(key=f"s:{n_sent}", kind="sentence", text=sentence, page=block.page,
                              rects=[block.bbox], parent_key=par.key, data={"ocr": True}))


def merge(pages: list[Item], tei: TeiResult | None, docling: DoclingResult | None,
          fallback: list[Item] | None = None) -> tuple[list[Item], list[Link]]:
    """Combine extractor output; page items come first, then document order."""
    body = list(tei.items) if tei else list(fallback or [])
    links = list(tei.links) if tei else []
    merger = _Merger(list(pages) + body, links)
    if docling is not None:
        for block in docling.of("section"):  # Docling says level 1 for every heading
            block.level = heading_level(heading_number(block.text), block.level)
        for block in docling.of("figure"):
            merger.visual(block, "figure", "fig", "Figure")
        for block in docling.of("table"):
            merger.visual(block, "table", "tab", "Table")
        for block in docling.of("equation"):
            merger.equation(block)
        sentence_pages = {i.page for i in merger.items if i.kind == "sentence"}
        merger.ocr_text([b for b in docling.of("text") if b.ocr and b.page not in sentence_pages])
    for ordinal, item in enumerate(merger.items):
        item.ordinal = ordinal
    assign_section_levels(merger.items)
    _section_links(merger.items, merger.links)
    return merger.items, merger.links


def _section_links(items: list[Item], links: list[Link]) -> None:
    """`in_section` links for figures, tables and equations (sentences use parent/section_key)."""
    keys = {i.key for i in items}
    for item in items:
        if item.kind in ("figure", "table", "equation") and item.section_key in keys:
            links.append(Link(item.key, item.section_key, "in_section"))
