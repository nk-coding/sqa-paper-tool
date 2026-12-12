from pdf_writer import stacked, text_pdf

from sqa_papers.ingest import pipeline
from sqa_papers.ingest.textlayer import render_crop

PARAGRAPH = ["The method works well. It beats the", "baseline by 3 points."]


def _pdf(tmp_path, lines=None):
    path = tmp_path / "tiny.pdf"
    path.write_bytes(text_pdf([lines or stacked(72, 100, PARAGRAPH, 13)]))
    return path


def test_without_grobid_and_docling_the_text_layer_gives_located_sentences(tmp_path, monkeypatch):
    monkeypatch.setenv("GROBID_URL", "http://127.0.0.1:9")  # nothing listens there
    monkeypatch.setenv("EMBED_MODEL", "")
    analysis = pipeline.analyse(_pdf(tmp_path), use_docling=False)
    sentences = [i for i in analysis.items if i.kind == "sentence"]
    assert [s.text for s in sentences] == ["The method works well.", "It beats the baseline by 3 points."]
    first, second = sentences
    assert first.page == 1 and len(first.rects) == 1 and 72 <= first.rects[0][0] < 80
    assert 88 < first.rects[0][1] < first.rects[0][3] < 104
    assert len(second.rects) == 2 and second.rects[1][1] > second.rects[0][3] - 2, "one box per line"
    assert first.parent_key == second.parent_key == "p:1"
    assert any(w.startswith("grobid:") for w in analysis.warnings)
    assert analysis.items[0].key == "page:1" and analysis.page_count == 1
    assert analysis.sources == ["pdfium"]


def test_lines_far_apart_are_separate_paragraphs(tmp_path, monkeypatch):
    monkeypatch.setenv("GROBID_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("EMBED_MODEL", "")
    lines = [(72, 100, "A heading line"), (72, 160, "A paragraph further down.")]
    analysis = pipeline.analyse(_pdf(tmp_path, lines), use_docling=False)
    assert [i.text for i in analysis.items if i.kind == "paragraph"] == [
        "A heading line", "A paragraph further down."]


def test_a_crop_renders_as_png(tmp_path):
    png = render_crop(_pdf(tmp_path), 1, [60, 80, 400, 120])
    assert png.startswith(b"\x89PNG")
    width, height = int.from_bytes(png[16:20]), int.from_bytes(png[20:24])
    assert (width, height) == (round((340 + 8) * 150 / 72), round((40 + 8) * 150 / 72))
