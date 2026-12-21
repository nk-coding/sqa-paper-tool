"""PDF → Analysis: run the extractors and merge them (no database access here)."""

from __future__ import annotations

import logging
from collections.abc import Callable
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


def run_grobid(pdf_path: Path, warnings: list[str], *, retry: bool = False,
               wait: float = 0.0) -> grobid.TeiResult | None:
    """GROBID's TEI, or None: the analysis goes on with the text layer, and the warning says why
    (``grobid: unreachable: …`` or ``grobid: failed: …``; the paper is then partial, ``ingest.gaps``).
    An unreachable GROBID is usually back soon: with ``retry`` that raises ``GrobidUnavailable`` (the job
    runs again later, ``ingest.handlers``); else it waits up to ``wait`` seconds for it and asks once more."""
    return _ask(_tei, pdf_path, warnings, retry, wait)


def read_header(pdf_path: Path, *, retry: bool = False, wait: float = 0.0) -> Header:
    """Only what GROBID reads off the first page (title, authors, …), for a file whose analysis is copied
    from a byte-identical one; empty when GROBID cannot say. Unreachable: as in ``run_grobid``."""
    return _ask(_header, pdf_path, [], retry, wait) or Header()


def _ask[T](read: Callable[[Path, str], T], pdf_path: Path, warnings: list[str], retry: bool,
            wait: float) -> T | None:
    url = setting("GROBID_URL", "http://localhost:8070")
    try:
        return read(pdf_path, url)
    except grobid.GrobidUnavailable as exc:
        if retry:
            raise
        if not (wait and grobid.wait_until_alive(url, wait)):
            return _without_grobid(pdf_path, warnings, exc)
    except Exception as exc:  # noqa: BLE001 - degrade to the text layer
        return _without_grobid(pdf_path, warnings, exc)
    try:
        return read(pdf_path, url)
    except Exception as exc:  # noqa: BLE001 - degrade to the text layer
        return _without_grobid(pdf_path, warnings, exc)


def _tei(pdf_path: Path, url: str) -> grobid.TeiResult:
    return grobid.parse_tei(grobid.process_fulltext(pdf_path, url))


def _header(pdf_path: Path, url: str) -> Header:
    return grobid.parse_header_tei(grobid.process_header(pdf_path, url))


def _without_grobid(pdf_path: Path, warnings: list[str], exc: Exception) -> None:
    what = "unreachable" if isinstance(exc, grobid.GrobidUnavailable) else "failed"
    warnings.append(f"grobid: {what}: {exc}")
    log.warning("GROBID %s for %s: %s", what, pdf_path, exc)
    return None


def analyse(pdf_path: Path, use_docling: bool = True, embed: bool = True, *, grobid_retry: bool = False,
            grobid_wait: float = 0.0) -> Analysis:
    """The analysis of a PDF; ``grobid_retry`` / ``grobid_wait``: what an unreachable GROBID does
    (``run_grobid``). GROBID runs first, so a retry costs little."""
    warnings: list[str] = []
    infos = page_infos(pdf_path)
    pages = page_items(infos)
    no_text = {p.page for p in infos if not p.has_text_layer}
    tei = run_grobid(pdf_path, warnings, retry=grobid_retry, wait=grobid_wait)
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
                    embedding=embedding, citations=tei.citations if tei else [],
                    unresolved_markers=tei.unresolved_markers if tei else 0)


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
