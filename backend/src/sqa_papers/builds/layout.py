"""Layout identity of a shadow (position) build and the real build, compared on their PDFs (PDFium,
``sqa_papers.pdf``).

The markers print nothing, so both PDFs must have the same pages with the same words in the same
order on the same baselines. A word may sit up to ``TOLERANCE_X`` points sideways: a whatsit at the
very start or end of a typeset line stops microtype's character protrusion there (pdfTeX skips
only glue, kerns, penalties, marks and empty boxes when it looks for the protruding character), so
a line that starts with a marked "W" or ends with a marked "." moves by a fraction of a point and
its spaces stretch by as much. Anything else (a different line break, page break, float placement)
moves words by more than that or onto other lines, and the positions are not used.
"""

from __future__ import annotations

import pypdfium2

from .. import pdf

TOLERANCE_X = 1.0    # points a word may move sideways (suppressed protrusion at a line edge)
TOLERANCE_Y = 0.05   # points a baseline may move


def page_heights(data: bytes) -> list[float]:
    """Media box height of every page in PDF points (to turn TeX's bottom-up positions top-down)."""
    with pdf.open_pdf(data) as doc:
        return [page.mediabox_height for page in doc.pages()]


def _page_difference(number: int, real: list[tuple[pdf.Box, str]], shadow: list[tuple[pdf.Box, str]]
                     ) -> str | None:
    """Words are (box, text); a box's bottom is the font's descent below the baseline, so a moved
    bottom is a moved line."""
    if [w for _, w in real] != [w for _, w in shadow]:
        return f"page {number}: the text differs"
    for (a, word), (b, _) in zip(real, shadow, strict=True):
        if abs(a[3] - b[3]) > TOLERANCE_Y:
            return f"page {number}: the line of {word!r} moved ({a[3]:.2f} → {b[3]:.2f} pt)"
        dx = max(abs(a[0] - b[0]), abs(a[2] - b[2]))
        if dx > TOLERANCE_X:
            return f"page {number}: {word!r} moved {dx:.2f} pt sideways"
    return None


def difference(real_pdf: bytes, shadow_pdf: bytes) -> str | None:
    """None when the shadow PDF is laid out like the real one, else what differs first."""
    try:
        with pdf.open_pdfs(real_pdf, shadow_pdf) as (real, shadow):
            if len(real) != len(shadow):
                return f"the page count differs ({len(real)} vs {len(shadow)})"
            for a, b in zip(real.pages(), shadow.pages(), strict=True):
                found = _page_difference(a.number, a.chars().words, b.chars().words)
                if found:
                    return found
    except pypdfium2.PdfiumError as exc:  # an unreadable PDF
        return f"a PDF could not be read: {exc}"
    return None
