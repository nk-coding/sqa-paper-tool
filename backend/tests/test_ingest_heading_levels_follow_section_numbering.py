"""Guards: section levels come from their numbering (GROBID emits flat divs, Docling says level 1
for every heading): ``3.2.1`` is level 3 under ``3.2``, ``A.1`` level 2 under appendix ``A``;
unnumbered headings keep their structure (nesting, else level 1)."""

from __future__ import annotations

from sqa_papers.ingest import align
from sqa_papers.ingest.docling_extract import DoclingBlock, DoclingResult
from sqa_papers.ingest.model import Item


def _sec(key: str, title: str, number: str | None = None, parent: str | None = None) -> Item:
    label = f"{number} {title}" if number else title
    return Item(key=key, kind="section", text=title, label=label, parent_key=parent)


def _structure() -> list[Item]:
    return [
        _sec("sec:abstract", "Abstract"),
        _sec("sec:1", "Introduction", "1"),
        _sec("sec:3", "Method", "3"),
        _sec("sec:3.2", "Data", "3.2"),
        _sec("sec:3.2.1", "Cleaning", "3.2.1"),
        _sec("sec:5", "Threats to validity"),                 # unnumbered, flat
        _sec("sec:6", "Details", parent="sec:3.2.1"),         # unnumbered, nested in the TEI
        _sec("sec:7", "4.1 Results from the text"),           # numbered only in its text
        _sec("sec:A", "Proofs", "A"),
        _sec("sec:A.1", "Lemma 1", "A.1"),
        _sec("sec:8", "A Study of Things"),                   # a capital word is no appendix number
        _sec("sec:references", "References"),
    ]


def test_heading_levels_and_parents_follow_the_numbering():
    items, _ = align.merge([], None, None, fallback=_structure())
    by_key = {i.key: i for i in items}
    levels = {k: (i.data or {}).get("level") for k, i in by_key.items()}
    assert levels == {"sec:abstract": 1, "sec:1": 1, "sec:3": 1, "sec:3.2": 2, "sec:3.2.1": 3, "sec:5": 1,
                      "sec:6": 4, "sec:7": 2, "sec:A": 1, "sec:A.1": 2, "sec:8": 1, "sec:references": 1}
    assert by_key["sec:3.2.1"].parent_key == "sec:3.2" and by_key["sec:3.2"].parent_key == "sec:3"
    assert by_key["sec:A.1"].parent_key == "sec:A" and by_key["sec:1"].parent_key is None


def test_docling_headings_get_levels_from_their_numbers():
    blocks = [DoclingBlock("section", 1, [0, 0, 1, 1], text=t, level=1)
              for t in ("2 Background", "2.3.1 Tokenisers", "A.2 Extra results", "Acknowledgements")]
    align.merge([], None, DoclingResult(blocks=blocks), fallback=[])
    assert [b.level for b in blocks] == [1, 3, 2, 1]
