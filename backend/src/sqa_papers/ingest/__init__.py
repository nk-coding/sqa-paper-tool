"""PDF analysis: GROBID + Docling + PDFium into citable items (docs/develop/ingest.md).

`pipeline.analyse(pdf_path)` turns a PDF into an `Analysis` (items, links, chunks,
header metadata); `store.save_analysis` writes it; `handlers` wires it into the job queue.
"""
