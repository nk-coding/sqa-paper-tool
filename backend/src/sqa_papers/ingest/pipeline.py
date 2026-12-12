"""PDF → Analysis: run the extractors and merge them (no database access here)."""

from __future__ import annotations

import logging
from pathlib import Path

from . import docling_extract, grobid
from ._cfg import setting
from .align import merge
from .chunking import build_chunks
from .embed import embed_texts
from .embed import enabled as embeddings_enabled
from .model import Analysis, Chunk, Header
from .textlayer import fallback_text_items, page_infos, page_items

log = logging.getLogger(__name__)


def run_grobid(pdf_path: Path, warnings: list[str]) -> grobid.TeiResult | None:
    url = setting("GROBID_URL", "http://localhost:8070")
    try:
        return grobid.parse_tei(grobid.process_fulltext(pdf_path, url))
    except Exception as exc:  # noqa: BLE001 - degrade to the text layer
        warnings.append(f"grobid: {exc}")
        log.warning("GROBID failed for %s: %s", pdf_path, exc)
        return None


def analyse(pdf_path: Path, use_docling: bool = True, embed: bool = True) -> Analysis:
    warnings: list[str] = []
    infos = page_infos(pdf_path)
    pages = page_items(infos)
    no_text = {p.page for p in infos if not p.has_text_layer}
    tei = run_grobid(pdf_path, warnings)
    docling = docling_extract.extract(pdf_path, ocr_pages=no_text) if use_docling else None
    if use_docling and docling is None:
        warnings.append("docling: not installed or failed; figures/tables from GROBID only")
    fallback = None if tei else fallback_text_items(pdf_path)
    items, links = merge(pages, tei, docling, fallback)
    if no_text and docling is None:
        warnings.append(f"pages without text layer and no OCR available: {sorted(no_text)}")
    chunks = build_chunks(items)
    embedding = embed_chunks(chunks, warnings) if embed and embeddings_enabled() and chunks else None
    sources = ["pdfium"] + (["grobid"] if tei else []) + (["docling"] if docling else [])
    return Analysis(items=items, links=links, header=tei.header if tei else Header(),
                    page_count=len(infos), chunks=chunks, warnings=warnings, sources=sources,
                    embedding=embedding)


def embed_chunks(chunks: list[Chunk], warnings: list[str]) -> dict | None:
    """Attach every vector that worked; returns the outcome summary (``embed.EmbedOutcome``)."""
    outcome = embed_texts([c.text for c in chunks])
    if outcome is None:
        return None
    for chunk, vec in zip(chunks, outcome.vectors, strict=True):
        chunk.embedding = vec
    summary = outcome.summary()
    missing = summary["total"] - summary["embedded"]
    if missing:
        warnings.append(f"embeddings: {missing} of {summary['total']} passages without vector "
                        "(found by keyword search only)")
    return summary
