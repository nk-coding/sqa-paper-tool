"""Plain data the ingest steps pass around before anything touches the database."""

from __future__ import annotations

from dataclasses import dataclass, field

Rect = list[float]  # [x0, y0, x1, y1] in PDF points, top-left origin


@dataclass
class Item:
    key: str
    kind: str
    text: str = ""
    label: str | None = None
    page: int | None = None  # 1-based
    rects: list[Rect] = field(default_factory=list)
    data: dict | None = None
    parent_key: str | None = None
    section_key: str | None = None
    ordinal: int = 0

    def locator(self) -> dict | None:
        if self.page is None:
            return None
        return {"page": self.page, "rects": [[round(v, 2) for v in r] for r in self.rects]}

    def bbox(self) -> Rect | None:
        """Union of rects on the item's first page."""
        if not self.rects:
            return None
        return [min(r[0] for r in self.rects), min(r[1] for r in self.rects),
                max(r[2] for r in self.rects), max(r[3] for r in self.rects)]


@dataclass
class Link:
    src_key: str
    dst_key: str
    kind: str  # caption_of | cites | refers_to | in_section


@dataclass
class Citation:
    """A citation marker in a sentence ("[34]", "(Smith et al., 2020)") naming one reference (ADR 12 §1).
    ``start``/``end`` are character offsets in the sentence's text; ``rects`` the marker's boxes."""

    sentence_key: str
    ref_key: str
    marker: str
    start: int
    end: int
    page: int | None = None
    rects: list[Rect] = field(default_factory=list)

    def locator(self) -> dict | None:
        if self.page is None:
            return None
        return {"page": self.page, "rects": [[round(v, 2) for v in r] for r in self.rects]}


@dataclass
class Chunk:
    text: str
    section_key: str | None
    page_from: int | None
    page_to: int | None
    item_keys: list[str]
    embedding: list[float] | None = None


@dataclass
class Header:
    title: str | None = None
    authors: list[dict] = field(default_factory=list)  # [{"name": ..., "orcid": ...}]
    year: int | None = None
    venue: str | None = None
    abstract: str | None = None
    doi: str | None = None
    arxiv_id: str | None = None


@dataclass
class Analysis:
    items: list[Item]
    links: list[Link]
    header: Header
    page_count: int
    chunks: list[Chunk] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)  # which extractors contributed
    embedding: dict | None = None  # {embedded, total, failed, ...} when embeddings are on
    citations: list[Citation] = field(default_factory=list)  # markers in sentences (GROBID only)
    unresolved_markers: int = 0  # bibliographic markers GROBID linked to no reference


def iou(a: Rect, b: Rect) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    if inter <= 0:
        return 0.0
    area = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / area if area > 0 else 0.0


def overlap_ratio(inner: Rect, outer: Rect) -> float:
    """Share of `inner` lying inside `outer`."""
    ix = max(0.0, min(inner[2], outer[2]) - max(inner[0], outer[0]))
    iy = max(0.0, min(inner[3], outer[3]) - max(inner[1], outer[1]))
    area = (inner[2] - inner[0]) * (inner[3] - inner[1])
    return (ix * iy) / area if area > 0 else 0.0
