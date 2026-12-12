"""Every outline entry and caption can be located on the page."""

from sqa_papers.ingest.grobid import parse_tei

TEI = """<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>T</title></titleStmt>
<sourceDesc><biblStruct><analytic/><monogr><imprint/></monogr></biblStruct></sourceDesc></fileDesc>
<profileDesc><abstract><div><p><s coords="1,100,200,300,10">An abstract sentence.</s></p></div></abstract>
</profileDesc></teiHeader><text><body><div><head n="1" coords="2,108,73,82,10">Introduction</head>
<p><s coords="2,108,90,300,10">Body text.</s></p>
<figure xml:id="fig_0" coords="3,210,405,191,8;3,196,72,218,322"><head>Figure 1 :</head><label>1</label>
<figDesc><div><p><s coords="3,210,405,191,8">Figure 1: The model.</s></p></div></figDesc>
</figure></div></body>
<back><div><listBibl><biblStruct xml:id="b0" coords="9,108,500,300,20"><analytic><title>Ref</title></analytic>
<monogr><imprint><date when="2017"/></imprint></monogr></biblStruct></listBibl></div></back></text></TEI>"""


def test_every_section_including_abstract_and_references_has_a_page():
    items = parse_tei(TEI).items
    pages = {i.key: i.page for i in items if i.kind == "section"}
    assert pages == {"sec:abstract": 1, "sec:1": 2, "sec:references": 9}


def test_a_caption_is_boxed_by_its_sentences():
    cap = next(i for i in parse_tei(TEI).items if i.kind == "caption")
    assert cap.page == 3
    assert cap.rects == [[210.0, 405.0, 401.0, 413.0]]
