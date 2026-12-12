"""Guard: every position read from a PDF (``sqa_papers.pdf``) is in PDF points on the page as shown,
crop box and page rotation applied, top-left origin, like pdf.js and the locators; a crop rendered
from such a box shows that text. Search ignores line breaks, hyphenation and ligatures."""

from __future__ import annotations

import zlib

import pytest
from pdf_writer import text_pdf

from sqa_papers import pdf

SIZE = (400.0, 300.0)


def _box(data: bytes, text: str) -> tuple[pdf.Box, tuple[float, float]]:
    with pdf.open_pdf(data) as doc:
        page = doc.page(1)
        return page.chars().find(text)[0], (page.width, page.height)


def test_an_upright_page_measures_from_the_top_left():
    box, size = _box(text_pdf([[(50, 40, "Upright words")]], size=SIZE), "Upright words")
    assert size == SIZE
    assert 49 <= box[0] < 52 and box[1] < 40 < box[3] and box[3] < 45


def _ink(png: bytes) -> float:
    """Share of dark bytes in an RGB PNG written by ``pdf.Page.png`` (one IDAT chunk)."""
    assert png.startswith(b"\x89PNG")
    width, height = int.from_bytes(png[16:20]), int.from_bytes(png[20:24])
    length = int.from_bytes(png[33:37])
    rows = zlib.decompress(png[41:41 + length])
    pixels = b"".join(rows[y * (width * 3 + 1) + 1:(y + 1) * (width * 3 + 1)] for y in range(height))
    return sum(b < 128 for b in pixels) / max(len(pixels), 1)


@pytest.mark.parametrize(("rotation", "expected_size"),
                         [(0, SIZE), (90, (300.0, 400.0)), (180, SIZE), (270, (300.0, 400.0))])
def test_a_rotated_page_measures_on_the_page_as_shown(rotation, expected_size):
    data = text_pdf([[(50, 40, "Turned words")]], size=SIZE, rotation=rotation)
    box, size = _box(data, "Turned words")
    assert size == expected_size
    assert 0 <= box[0] < box[2] <= size[0] and 0 <= box[1] < box[3] <= size[1]
    with pdf.open_pdf(data) as doc:  # the text is drawn where its box says, and nowhere else
        page = doc.page(1)
        assert _ink(page.png(144, box)) > 0.05
        assert _ink(page.png(72)) < 0.01


def test_the_search_ignores_line_breaks_hyphenation_and_ligatures():
    data = text_pdf([[(50, 40, "The classifier gener-"), (50, 54, "alises well.")]], size=SIZE)
    with pdf.open_pdf(data) as doc:
        chars = doc.page(1).chars()
    hyphen = pdf.LINE_END_HYPHEN
    assert [line.text for line in chars.lines] == ["The classifier gener" + hyphen, "alises well."]
    boxes = chars.find("classifier generalises well.")
    assert len(boxes) == 2 and boxes[0][3] < boxes[1][1] + 2, "one box per line"
    assert pdf.search_key("The classi\ufb01er gener-\nalises") == pdf.search_key("Theclassifier generalises")


def test_metadata_keys_are_lower_case_and_page_numbers_one_based():
    with pdf.open_pdf(text_pdf([[(50, 40, "One")], [(50, 40, "Two")]])) as doc:
        assert len(doc) == 2 and [p.number for p in doc.pages()] == [1, 2]
        assert all(k == k.lower() for k in doc.metadata())
        with pytest.raises(ValueError):
            doc.page(3)
