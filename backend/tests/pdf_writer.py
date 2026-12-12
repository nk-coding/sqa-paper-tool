"""Test PDFs with a real text layer, written with PDFium (Helvetica, one text object per line)."""

from __future__ import annotations

import ctypes
import io

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

A4 = (595.0, 842.0)
Line = tuple[float, float, str]  # x, baseline y from the top, text


def text_pdf(pages: list[list[Line]], size: tuple[float, float] = A4, fontsize: float = 11,
             rotation: int = 0) -> bytes:
    doc = pdfium.PdfDocument.new()
    try:
        for lines in pages:
            page = doc.new_page(*size)
            for x, y, text in lines:
                obj = pdfium_c.FPDFPageObj_NewTextObj(doc.raw, b"Helvetica", ctypes.c_float(fontsize))
                wide = ctypes.create_string_buffer((text + "\0").encode("utf-16-le"))
                pdfium_c.FPDFText_SetText(obj, ctypes.cast(wide, ctypes.POINTER(pdfium_c.FPDF_WCHAR)))
                pdfium_c.FPDFPageObj_Transform(obj, 1, 0, 0, 1, x, size[1] - y)
                pdfium_c.FPDFPage_InsertObject(page.raw, obj)
            pdfium_c.FPDFPage_GenerateContent(page.raw)
            if rotation:
                page.set_rotation(rotation)
        out = io.BytesIO()
        doc.save(out)
        return out.getvalue()
    finally:
        doc.close()


def stacked(x: float, y: float, lines: list[str], leading: float) -> list[Line]:
    """``lines`` one below the other, starting at baseline ``y``."""
    return [(x, y + leading * i, text) for i, text in enumerate(lines)]
