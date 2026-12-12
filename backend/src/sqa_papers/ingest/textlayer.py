"""The PDF's own text layer (via ``sqa_papers.pdf``): page facts, figure/table crops, and a fallback
that turns the text layer into paragraphs and located sentences when GROBID is unavailable.

`render_crop` is also used by the item image routes (stream D).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .. import pdf
from .model import Item, Rect

MIN_TEXT_CHARS = 40  # fewer extractable characters than this → page needs OCR
PARAGRAPH_GAP = 0.6  # a line further below the last than this many line heights starts a paragraph

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z(\[])")


@dataclass
class PageInfo:
    page: int  # 1-based
    width: float
    height: float
    text: str

    @property
    def has_text_layer(self) -> bool:
        return len(self.text.strip()) >= MIN_TEXT_CHARS


def clean_text(text: str) -> str:
    """One line of plain text: ligatures spelled out, hyphenated line ends joined, spaces collapsed."""
    text = "".join(pdf.LIGATURES.get(c, c) for c in text.replace("\u00ad", ""))
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    return re.sub(r"\s+", " ", re.sub(pdf.LINE_END_HYPHEN + r"\s*", "", text)).strip()


def page_infos(pdf_path: Path) -> list[PageInfo]:
    with pdf.open_pdf(pdf_path) as doc:
        return [PageInfo(page=p.number, width=p.width, height=p.height, text=clean_text(p.text()))
                for p in doc.pages()]


def page_items(infos: list[PageInfo]) -> list[Item]:
    return [Item(key=f"page:{p.page}", kind="page", text=p.text, label=f"Page {p.page}", page=p.page,
                 rects=[[0.0, 0.0, p.width, p.height]], data={"width": p.width, "height": p.height,
                                                               "text_layer": p.has_text_layer})
            for p in infos]


def render_crop(pdf_path: Path | str, page: int, rect: Rect, dpi: int = 150, pad: float = 4.0) -> bytes:
    """PNG of `rect` (PDF points, top-left origin) on 1-based `page`."""
    with pdf.open_pdf(pdf_path) as doc:
        return doc.page(page).png(dpi, (rect[0] - pad, rect[1] - pad, rect[2] + pad, rect[3] + pad))


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]


def paragraphs(lines: list[pdf.Line]) -> list[list[pdf.Line]]:
    """Lines in reading order grouped into paragraphs: a line joins the paragraph above when it
    starts close below its last line and overlaps it horizontally (same column)."""
    groups: list[list[pdf.Line]] = []
    for line in lines:
        last = groups[-1][-1].box if groups else None
        height = (last[3] - last[1]) if last else 0.0
        if last and 0 <= line.box[1] - last[3] <= PARAGRAPH_GAP * height \
                and line.box[0] < last[2] and line.box[2] > last[0]:
            groups[-1].append(line)
        else:
            groups.append([line])
    return groups


def fallback_text_items(pdf_path: Path) -> list[Item]:
    """Paragraphs and sentences from the text layer alone (no GROBID, no Docling).

    A sentence's locator is its line boxes where the search finds it inside its paragraph
    (``pdf.Chars.find``), else the paragraph's box.
    """
    items: list[Item] = []
    counts = {"paragraph": 0, "sentence": 0}
    with pdf.open_pdf(pdf_path) as doc:
        for page in doc.pages():
            chars = page.chars()
            for group in paragraphs(chars.lines):
                text = clean_text("\n".join(line.text for line in group))
                if len(text) >= 3:
                    items += _paragraph(page.number, chars, group, text, counts)
    return items


def _paragraph(page: int, chars: pdf.Chars, group: list[pdf.Line], text: str,
               counts: dict[str, int]) -> list[Item]:
    """The paragraph item and its sentence items; ``counts`` numbers them across the paper."""
    box = group[0].box
    for line in group[1:]:
        box = pdf.union(box, line.box)
    counts["paragraph"] += 1
    par = Item(key=f"p:{counts['paragraph']}", kind="paragraph", text=text, page=page, rects=[list(box)])
    out = [par]
    for sentence in split_sentences(text):
        counts["sentence"] += 1
        rects = chars.find(sentence, group[0].start, group[-1].end) or [box]
        out.append(Item(key=f"s:{counts['sentence']}", kind="sentence", text=sentence, page=page,
                        rects=[list(r) for r in rects], parent_key=par.key))
    return out
