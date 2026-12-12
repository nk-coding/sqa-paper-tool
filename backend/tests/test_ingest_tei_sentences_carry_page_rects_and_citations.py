from pathlib import Path

from sqa_papers.ingest.grobid import parse_coords, parse_tei

FIXTURE = Path(__file__).parent / "fixtures" / "ingest_sample.tei.xml"


def _parsed():
    return parse_tei(FIXTURE.read_bytes())


def test_coordinates_become_top_left_rects_on_the_first_page():
    page, rects = parse_coords("3,10,20,30,5;3,10,26,10,5;4,0,0,1,1")
    assert page == 3
    assert rects == [[10, 20, 40, 25], [10, 26, 20, 31]]


def test_header_metadata_is_read_without_consolidation():
    h = _parsed().header
    assert h.title == "A Tiny Study of Citable Sentences"
    assert [a["name"] for a in h.authors] == ["Ada Lovelace", "Alan Turing"]
    assert h.authors[0]["orcid"] == "0000-0000-0000-0001"
    assert (h.doi, h.arxiv_id, h.year, h.venue) == (
        "10.1234/tiny.2024",
        "2405.01234",
        2024,
        "Journal of Tests",
    )


def test_every_sentence_has_a_page_rects_and_a_section():
    sentences = [i for i in _parsed().items if i.kind == "sentence"]
    assert [s.key for s in sentences] == ["s:1", "s:2", "s:3", "s:4"]
    for s in sentences:
        assert s.page and s.rects and s.section_key
    assert sentences[1].rects == [[72, 370, 522, 380], [72, 382, 272, 392]]
    assert sentences[3].section_key == "sec:1.1"


def test_callouts_link_sentences_to_references_figures_and_tables():
    links = {(link.src_key, link.dst_key, link.kind) for link in _parsed().links}
    assert ("s:2", "ref:1", "cites") in links
    assert ("s:3", "fig:1", "refers_to") in links
    assert ("s:4", "tab:1", "refers_to") in links
    assert ("cap:fig:1", "fig:1", "caption_of") in links


def test_figures_tables_equations_and_references_get_numbered_keys():
    by_key = {i.key: i for i in _parsed().items}
    assert by_key["fig:1"].label == "Figure 1" and by_key["fig:1"].text == "Overview of the pipeline."
    assert by_key["tab:1"].data["rows"] == [["Model", "Acc"], ["Ours", "42"]]
    assert by_key["eq:1"].text == "E = mc^2"
    ref = by_key["ref:1"].data
    assert (ref["title"], ref["doi"], ref["year"]) == ("An Earlier Result", "10.5555/earlier", 2020)
