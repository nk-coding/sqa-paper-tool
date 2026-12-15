"""Guard (ADR 3 §2): template DOIs a draft carries before publication (ACM's
``10.1145/nnnnnnn.nnnnnnn``, the acmart sample DOI) are never taken as a paper's identifier."""

from sqa_papers.identifiers import find_in_text, is_placeholder_doi


def test_template_dois_are_placeholders_and_real_ones_are_not():
    for doi in ("10.1145/nnnnnnn.nnnnnnn", "10.1145/3XXXXXX.XXXXXXX", "10.1145/1122445.1122456"):
        assert is_placeholder_doi(doi), doi
    for doi in ("10.1145/3368089.3409741", "10.48550/arxiv.2401.01234", "10.1109/next.2020.1"):
        assert not is_placeholder_doi(doi), doi


def test_a_first_page_with_a_template_doi_yields_only_the_real_identifiers():
    page = (
        "ACM Reference Format ... https://doi.org/10.1145/nnnnnnn.nnnnnnn cites doi:10.1145/3368089.3409741"
    )
    assert [i.ref for i in find_in_text(page)] == ["doi:10.1145/3368089.3409741"]
