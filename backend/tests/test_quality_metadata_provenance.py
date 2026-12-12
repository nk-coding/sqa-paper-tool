"""Authoritative metadata replaces PDF-parsed values but never what a user typed."""

from sqa_papers.metadata import fields_to_apply, parse_crossref

GROBID_ROW = {
    "title": "Attention Is All You Need",
    "authors": [{"name": "Google Brain"}, {"name": "Ashish Vaswani"}],
    "year": 2023,
    "venue": "",
    "abstract": "The dominant sequence transduction models …",
    "metadata": {"ingest": {"sources": ["grobid"]}},
}
ARXIV = {
    "source": "arxiv",
    "title": "Attention Is All You Need",
    "authors": [{"name": "Ashish Vaswani"}, {"name": "Noam Shazeer"}],
    "year": 2017,
    "venue": "arXiv",
    "abstract": "The dominant sequence transduction models are based on …",
}


def test_arxiv_replaces_authors_and_year_that_came_from_grobid():
    fields = fields_to_apply(GROBID_ROW, ARXIV)
    assert fields["authors"] == ARXIV["authors"]
    assert fields["year"] == 2017
    assert fields["venue"] == "arXiv"
    assert "title" not in fields  # unchanged value is not rewritten


def test_a_user_typed_field_is_never_overwritten():
    row = dict(GROBID_ROW, metadata={"ingest": {}, "sources": {"year": "user", "authors": "user"}})
    fields = fields_to_apply(row, ARXIV)
    assert "year" not in fields and "authors" not in fields


def test_without_ingest_existing_values_count_as_user_input():
    row = dict(GROBID_ROW, metadata={})
    assert fields_to_apply(row, ARXIV) == {"venue": "arXiv"}


def test_arxiv_does_not_downgrade_crossref_values():
    row = dict(GROBID_ROW, venue="KDD", metadata={"sources": {"venue": "crossref", "year": "crossref"}})
    fields = fields_to_apply(row, ARXIV)
    assert "venue" not in fields and "year" not in fields


def test_crossref_title_keeps_its_subtitle_and_unescapes_entities():
    meta = parse_crossref({
        "title": ["Optuna"],
        "subtitle": ["A Next-generation Hyperparameter Optimization Framework"],
        "container-title": ["Proc. 25th ACM SIGKDD Conf. on Knowledge Discovery &amp; Data Mining"],
        "DOI": "10.1145/3292500.3330701",
        "issued": {"date-parts": [[2019, 7, 25]]},
    })
    assert meta["title"] == "Optuna: A Next-generation Hyperparameter Optimization Framework"
    assert "&amp;" not in meta["venue"] and "& Data Mining" in meta["venue"]
    assert meta["year"] == 2019
