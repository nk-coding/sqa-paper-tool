"""ADR 12 §1: GROBID's bibliographic ``<ref>``s become citation markers: the printed text, where it
stands in the sentence's text (so a text view can wrap it), its boxes on the page, and the reference
entry it names. A range names each reference it covers; a ``<ref>`` GROBID linked to no entry is only
counted."""

from pathlib import Path

from sqa_papers.ingest.grobid import parse_tei

FIXTURE = Path(__file__).parent / "fixtures" / "ingest_sample.tei.xml"

TEI = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>T</title></titleStmt>
</fileDesc></teiHeader><text><body><div><head n="1">Intro</head>
<p><s coords="1,72,100,400,10">In 2 studies <ref type="bibr" target="#b1" coords="1,150,100,12,9">2</ref>
 and  later <ref type="bibr" target="#b0 #b1" coords="1,200,100,30,9">[1, 2]</ref>, models
 improved <ref type="bibr">(Doe, 2021)</ref>.</s></p></div></body>
<back><div type="references"><listBibl>
<biblStruct xml:id="b0"><analytic><title level="a">First</title></analytic>
 <monogr><imprint/></monogr></biblStruct>
<biblStruct xml:id="b1"><analytic><title level="a">Second</title></analytic>
 <monogr><imprint/></monogr></biblStruct>
</listBibl></div></back></text></TEI>"""


def test_markers_keep_their_text_offsets_and_boxes_and_name_their_references():
    tei = parse_tei(TEI)
    sentence = next(i for i in tei.items if i.kind == "sentence")
    marks = [(c.sentence_key, c.ref_key, c.marker, sentence.text[c.start:c.end]) for c in tei.citations]
    # "2" is found where the marker stands, not in "In 2 studies".
    assert marks == [
        ("s:1", "ref:2", "2", "2"),
        ("s:1", "ref:1", "[1, 2]", "[1, 2]"),
        ("s:1", "ref:2", "[1, 2]", "[1, 2]"),
    ]
    assert tei.citations[0].start == sentence.text.index("2", 5)
    assert tei.citations[0].locator() == {"page": 1, "rects": [[150.0, 100.0, 162.0, 109.0]]}
    assert tei.unresolved_markers == 1  # "(Doe, 2021)" has no target


def test_the_sample_papers_marker_names_its_reference_beside_the_sentence_level_link():
    tei = parse_tei(FIXTURE.read_bytes())
    assert [(c.sentence_key, c.ref_key, c.marker) for c in tei.citations] == [("s:2", "ref:1", "[1]")]
    sentence = next(i for i in tei.items if i.key == "s:2")
    c = tei.citations[0]
    assert sentence.text[c.start:c.end] == "[1]" and c.page is None
