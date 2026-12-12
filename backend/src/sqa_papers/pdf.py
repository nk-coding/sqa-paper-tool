"""Every PDF the backend reads goes through here: PDFium via pypdfium2 (BSD-3-Clause / Apache-2.0).

Positions are PDF points on the page as shown (crop box, page rotation applied), top-left origin: the
frame of pdf.js and of every locator. PDFium is not thread-safe, not even across documents, so every
use holds one process-wide lock; it is Docling's own PDFium lock when Docling is installed (the
worker runs both). Rationale and the search rules: docs/develop/ingest.md, "PDF engine".
"""

from __future__ import annotations

import struct
import threading
import zlib
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

try:  # Docling serialises its PDFium calls with this lock: share it
    from docling.utils.locks import pypdfium2_lock as LOCK
except ImportError:
    LOCK = threading.Lock()

Source = Path | str | bytes
Box = tuple[float, float, float, float]  # x0, y0, x1, y1

LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}
# A hyphen PDFium found at a line end: U+FFFE in its text, code 0x02 per character (read as U+FFFE).
LINE_END_HYPHEN = "￾"
# Left out of the search key: hyphens (soft, hard, line-end) and replacement marks.
UNKEYED = frozenset("-­‐￾�")
LINE_BREAKS = frozenset("\r\n")


def search_key(text: str) -> str:
    """``text`` as the search compares it: no whitespace, no hyphens, ligatures spelled out."""
    return "".join(LIGATURES.get(c, c) for c in text if not (c.isspace() or c in UNKEYED))


@dataclass
class Line:
    """One text line in reading order; ``start``/``end`` delimit its characters in ``Chars.key``."""
    text: str
    box: Box
    start: int
    end: int


@dataclass
class Chars:
    """A page's characters: the search key with one box per key character, lines and words."""
    key: str = ""
    boxes: list[Box] = field(default_factory=list)
    line_of: list[int] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    words: list[tuple[Box, str]] = field(default_factory=list)

    def find(self, text: str, start: int = 0, end: int | None = None) -> list[Box]:
        """Line boxes of the first occurrence of ``text`` in ``key[start:end]``; [] when absent."""
        needle = search_key(text)
        at = self.key.find(needle, start, len(self.key) if end is None else end) if needle else -1
        if at < 0:
            return []
        out: dict[int, Box] = {}
        for i in range(at, at + len(needle)):
            out[self.line_of[i]] = union(out.get(self.line_of[i]), self.boxes[i])
        return list(out.values())


def union(a: Box | None, b: Box) -> Box:
    return b if a is None else (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


class _Builder:
    """Collects characters into ``Chars``: key, words and lines. A line ends at PDFium's line break
    and where the next character does not continue it (PDFium writes no break after a line-end
    hyphen): its middle lies outside the line's height, or it ends left of where the previous began."""

    def __init__(self) -> None:
        self.chars = Chars()
        self.key: list[str] = []
        self.text: list[str] = []
        self.line_box: Box | None = None
        self.word: list[str] = []
        self.word_box: Box | None = None
        self.line_start = 0
        self.last: Box | None = None

    def continues(self, box: Box) -> bool:
        line, last = self.line_box, self.last
        return line is None or last is None or (line[1] <= (box[1] + box[3]) / 2 <= line[3]
                                                 and box[2] > last[0])

    def add(self, ch: str, box: Box | None) -> None:
        if ch in LINE_BREAKS or (box is not None and not self.continues(box)):
            self.end_line()
            if ch in LINE_BREAKS:
                return
        self.text.append(ch)
        if ch.isspace() or box is None:
            self.end_word()
            return
        self.word.append(ch)
        self.word_box, self.line_box, self.last = union(self.word_box, box), union(self.line_box, box), box
        if ch not in UNKEYED:
            for c in LIGATURES.get(ch, ch):
                self.key.append(c)
                self.chars.boxes.append(box)
                self.chars.line_of.append(len(self.chars.lines))

    def end_word(self) -> None:
        if self.word_box is not None:
            self.chars.words.append((self.word_box, "".join(self.word)))
        self.word, self.word_box = [], None

    def end_line(self) -> None:
        self.end_word()
        if self.line_box is not None:
            self.chars.lines.append(Line("".join(self.text), self.line_box, self.line_start, len(self.key)))
        self.text, self.line_box, self.line_start, self.last = [], None, len(self.key), None

    def done(self) -> Chars:
        self.end_line()
        self.chars.key = "".join(self.key)
        return self.chars


def _viewer(page: pdfium.PdfPage) -> Callable[[float, float, float, float], Box]:
    """Maps a PDFium box (page space, bottom-up) to the page as shown (top-left origin, rotated)."""
    x0, y0, x1, y1 = page.get_cropbox()
    turn = {0: lambda x, y: (x - x0, y1 - y), 90: lambda x, y: (y - y0, x - x0),
            180: lambda x, y: (x1 - x, y - y0), 270: lambda x, y: (y1 - y, x1 - x)}[page.get_rotation()]

    def view(x0: float, y0: float, x1: float, y1: float) -> Box:
        (ax, ay), (bx, by) = turn(x0, y0), turn(x1, y1)
        return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))

    return view


class Page:
    def __init__(self, page: pdfium.PdfPage, number: int):
        self._page = page
        self.number = number  # 1-based
        self.width, self.height = page.get_size()

    @property
    def mediabox_height(self) -> float:
        box = self._page.get_mediabox(fallback_ok=False)  # PDFium does not inherit it from the page tree
        return box[3] - box[1] if box else self.height

    def text(self) -> str:
        return self._page.get_textpage().get_text_range()

    def chars(self) -> Chars:
        tp, view, build = self._page.get_textpage(), _viewer(self._page), _Builder()
        rect = pdfium_c.FS_RECTF()
        for i in range(tp.count_chars()):
            code = pdfium_c.FPDFText_GetUnicode(tp, i)
            ch = LINE_END_HYPHEN if code == 2 else chr(code or 0xFFFD)
            ok = not ch.isspace() and pdfium_c.FPDFText_GetLooseCharBox(tp, i, rect)
            build.add(ch, view(rect.left, rect.bottom, rect.right, rect.top) if ok else None)
        return build.done()

    def png(self, dpi: float, clip: Box | None = None) -> bytes:
        """The page (or ``clip`` of it, cut to the page) rendered at ``dpi`` as an RGB PNG."""
        x0, y0, x1, y1 = clip or (0.0, 0.0, self.width, self.height)
        crop = (max(0.0, x0), max(0.0, self.height - y1), max(0.0, self.width - x1), max(0.0, y0))
        bitmap = self._page.render(scale=dpi / 72, crop=crop, rev_byteorder=True,
                                   force_bitmap_format=pdfium_c.FPDFBitmap_BGR)
        return _png(bytes(bitmap.buffer), bitmap.width, bitmap.height, bitmap.stride)


def _png(buffer: bytes, width: int, height: int, stride: int) -> bytes:
    rows = b"".join(b"\x00" + buffer[y * stride:y * stride + width * 3] for y in range(height))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


class Document:
    def __init__(self, doc: pdfium.PdfDocument):
        self._doc = doc

    def __len__(self) -> int:
        return len(self._doc)

    def page(self, number: int) -> Page:
        """1-based page ``number``."""
        if not 1 <= number <= len(self._doc):
            raise ValueError(f"page {number} is not in the PDF ({len(self._doc)} pages)")
        return Page(self._doc[number - 1], number)

    def pages(self) -> Iterator[Page]:
        return (self.page(n) for n in range(1, len(self._doc) + 1))

    def metadata(self) -> dict[str, str]:
        """Info dictionary with lower-case keys (``title``, ``author``, …), empty values left out."""
        return {k.lower(): v for k, v in self._doc.get_metadata_dict(skip_empty=True).items()}


@contextmanager
def open_pdfs(*sources: Source) -> Iterator[tuple[Document, ...]]:
    """Open every source under the PDFium lock; unreadable PDFs raise ``pdfium.PdfiumError``."""
    with LOCK, ExitStack() as stack:
        docs = []
        for source in sources:
            doc = pdfium.PdfDocument(source if isinstance(source, bytes) else str(source))
            stack.callback(doc.close)
            docs.append(Document(doc))
        yield tuple(docs)


@contextmanager
def open_pdf(source: Source) -> Iterator[Document]:
    with open_pdfs(source) as (doc,):
        yield doc
