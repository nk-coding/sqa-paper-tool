"""Docling (optional extra `ingest`): layout, figures, tables with cell structure,
formula LaTeX, and OCR for pages without a text layer.

Docling is imported lazily; without it the pipeline runs on GROBID + PDFium alone.
All boxes are converted to top-left-origin PDF points.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .model import Rect

log = logging.getLogger(__name__)

_CAPTION_NUM = re.compile(r"^\s*(fig(?:ure)?|tab(?:le)?)\.?\s*([A-Z]?\d+[a-z]?)", re.IGNORECASE)


@dataclass
class DoclingBlock:
    kind: str  # figure | table | equation | text | section
    page: int  # 1-based
    bbox: Rect
    text: str = ""
    caption: str = ""
    number: str | None = None  # "3" from "Figure 3:"
    rows: list[list[str]] | None = None
    latex: str | None = None
    level: int | None = None
    ocr: bool = False


@dataclass
class DoclingResult:
    blocks: list[DoclingBlock] = field(default_factory=list)
    markdown: str = ""

    def of(self, kind: str) -> list[DoclingBlock]:
        return [b for b in self.blocks if b.kind == kind]


def available() -> bool:
    try:
        import docling  # noqa: F401
    except ImportError:
        return False
    return True


@lru_cache(maxsize=1)
def _converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    opts = PdfPipelineOptions()
    opts.do_ocr = True  # only bitmap regions / pages without a text layer are OCR'd
    opts.do_table_structure = True
    opts.table_structure_options.do_cell_matching = True
    # CodeFormula is a small VLM: minutes per paper on CPU, so LaTeX is opt-in.
    # GROBID still yields equation items (text + coords) without it.
    opts.do_formula_enrichment = os.environ.get("DOCLING_FORMULAS", "").lower() in ("1", "true", "yes")
    opts.generate_picture_images = False  # crops are rendered on demand from the bbox
    opts.generate_page_images = False
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def _caption_number(caption: str) -> str | None:
    m = _CAPTION_NUM.match(caption or "")
    return m.group(2) if m else None


def _top_left(item, doc) -> tuple[int, Rect] | None:
    if not getattr(item, "prov", None):
        return None
    prov = item.prov[0]
    page = doc.pages.get(prov.page_no) if hasattr(doc.pages, "get") else doc.pages[prov.page_no]
    height = page.size.height if page is not None else None
    bbox = prov.bbox
    if height is not None and hasattr(bbox, "to_top_left_origin"):
        bbox = bbox.to_top_left_origin(page_height=height)
    left, top, right, bottom = bbox.l, bbox.t, bbox.r, bbox.b
    return prov.page_no, [min(left, right), min(top, bottom), max(left, right), max(top, bottom)]


def _table_rows(item, doc) -> list[list[str]] | None:
    try:
        frame = item.export_to_dataframe(doc=doc)
    except TypeError:  # older docling-core without the doc parameter
        frame = item.export_to_dataframe()
    except Exception:  # noqa: BLE001 - a broken table must not fail the paper
        return None
    header = [str(c) for c in frame.columns]
    return [header] + [[str(v) for v in row] for row in frame.itertuples(index=False)]


def _block(item, doc, ocr_pages: set[int]) -> DoclingBlock | None:
    from docling_core.types.doc import DocItemLabel, PictureItem, SectionHeaderItem, TableItem

    where = _top_left(item, doc)
    if where is None:
        return None
    page, bbox = where
    if isinstance(item, PictureItem):
        caption = item.caption_text(doc) or ""
        return DoclingBlock("figure", page, bbox, caption=caption, number=_caption_number(caption))
    if isinstance(item, TableItem):
        caption = item.caption_text(doc) or ""
        return DoclingBlock("table", page, bbox, caption=caption, number=_caption_number(caption),
                            rows=_table_rows(item, doc))
    label = getattr(item, "label", None)
    text = getattr(item, "text", "") or ""
    if label == DocItemLabel.FORMULA:
        return DoclingBlock("equation", page, bbox, text=text, latex=text or None)
    if isinstance(item, SectionHeaderItem):
        return DoclingBlock("section", page, bbox, text=text, level=getattr(item, "level", None))
    if text and page in ocr_pages:
        return DoclingBlock("text", page, bbox, text=text, ocr=True)
    return None


def _near(a: Rect, b: Rect, gap: float = 36.0) -> bool:
    """Side-by-side panels (rows overlap) or stacked panels (columns overlap, `gap` points apart)."""
    rows_overlap = a[1] < b[3] and b[1] < a[3]
    cols_overlap = a[0] < b[2] and b[0] < a[2]
    stacked = cols_overlap and a[1] <= b[3] + gap and b[1] <= a[3] + gap
    return rows_overlap or stacked


def _merge_figure_fragments(blocks: list[DoclingBlock]) -> list[DoclingBlock]:
    """Docling splits multi-panel figures; an uncaptioned panel next to a captioned figure
    on the same page is folded into that figure's box instead of becoming a figure of its own."""
    captioned = [b for b in blocks if b.kind == "figure" and b.caption]
    kept: list[DoclingBlock] = []
    for block in blocks:
        if block.kind == "figure" and not block.caption:
            host = next((c for c in captioned if c.page == block.page and _near(c.bbox, block.bbox)), None)
            if host is not None:
                host.bbox = [min(host.bbox[0], block.bbox[0]), min(host.bbox[1], block.bbox[1]),
                             max(host.bbox[2], block.bbox[2]), max(host.bbox[3], block.bbox[3])]
                continue
        kept.append(block)
    return kept


def extract(pdf_path: Path, ocr_pages: set[int] | None = None) -> DoclingResult | None:
    """Run Docling on the PDF; `None` when Docling is not installed or fails.

    `ocr_pages` (1-based) are pages without a text layer: their text blocks are kept so
    the pipeline can build sentences from OCR output.
    """
    if not available():
        return None
    try:
        doc = _converter().convert(str(pdf_path)).document
    except Exception as exc:  # noqa: BLE001
        log.warning("docling failed on %s: %s", pdf_path, exc)
        return None
    result = DoclingResult()
    for item, _level in doc.iterate_items():
        block = _block(item, doc, ocr_pages or set())
        if block is not None:
            result.blocks.append(block)
    result.blocks = _merge_figure_fragments(result.blocks)
    try:
        result.markdown = doc.export_to_markdown()
    except Exception:  # noqa: BLE001
        result.markdown = ""
    return result
