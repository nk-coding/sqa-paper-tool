from pathlib import Path

from sqa_papers.ingest.align import merge
from sqa_papers.ingest.docling_extract import DoclingBlock, DoclingResult
from sqa_papers.ingest.grobid import parse_tei

FIXTURE = Path(__file__).parent / "fixtures" / "ingest_sample.tei.xml"


def _merged(blocks):
    return merge([], parse_tei(FIXTURE.read_bytes()), DoclingResult(blocks=blocks))


def test_a_docling_box_and_table_cells_replace_grobid_guesses():
    items, _ = _merged(
        [
            DoclingBlock("figure", 1, [110, 510, 390, 690], caption="Figure 1: Overview", number="1"),
            DoclingBlock(
                "table",
                2,
                [95, 160, 480, 260],
                caption="Table 1: Results",
                number="1",
                rows=[["Model", "Acc"], ["Ours", "42.0"]],
            ),
            DoclingBlock("equation", 1, [205, 421, 395, 438], text="E=mc^2", latex="E = mc^{2}"),
        ]
    )
    by_key = {i.key: i for i in items}
    assert by_key["fig:1"].rects == [[110, 510, 390, 690]]
    assert by_key["tab:1"].data["rows"][1] == ["Ours", "42.0"]
    assert by_key["eq:1"].data["latex"] == "E = mc^{2}"
    assert sum(1 for i in items if i.kind == "figure") == 1


def test_a_figure_only_docling_found_is_added_with_its_caption():
    items, links = _merged(
        [DoclingBlock("figure", 2, [72, 300, 500, 600], caption="Figure 2: Extra", number="2")]
    )
    by_key = {i.key: i for i in items}
    assert by_key["fig:2"].label == "Figure 2" and by_key["fig:2"].page == 2
    assert by_key["fig:2"].section_key == "sec:1.1"
    assert any(link.src_key == "cap:fig:2" and link.kind == "caption_of" for link in links)


def test_ocr_text_fills_pages_without_sentences_only():
    items, _ = _merged(
        [DoclingBlock("text", 5, [50, 50, 500, 90], text="Scanned page. It has two sentences.", ocr=True)]
    )
    ocr = [i for i in items if i.kind == "sentence" and i.page == 5]
    assert [s.text for s in ocr] == ["Scanned page.", "It has two sentences."]
    assert all(s.data == {"ocr": True} for s in ocr)
