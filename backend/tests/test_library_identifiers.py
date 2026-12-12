"""Guards for identifier parsing: every common spelling of a DOI/arXiv id maps to one canonical ref."""

import pytest

from sqa_papers import identifiers
from sqa_papers.identifiers import Identifier


@pytest.mark.parametrize("raw", [
    "10.1145/3597503.3639187",
    "doi:10.1145/3597503.3639187",
    "DOI: 10.1145/3597503.3639187",
    "https://doi.org/10.1145/3597503.3639187",
    "http://dx.doi.org/10.1145/3597503.3639187",
    "https://doi.org/10.1145%2F3597503.3639187",
    "10.1145/3597503.3639187.",
])
def test_every_doi_spelling_maps_to_one_lowercase_ref(raw):
    assert identifiers.parse(raw) == Identifier("doi", "10.1145/3597503.3639187")


def test_doi_refs_are_lower_case():
    assert identifiers.parse("10.1109/ICSE.2024.00012").ref == "doi:10.1109/icse.2024.00012"


@pytest.mark.parametrize("raw, expected", [
    ("2401.01234", "2401.01234"),
    ("2401.01234v3", "2401.01234"),
    ("arXiv:2401.01234v2", "2401.01234"),
    ("arxiv:1501.0001", "1501.0001"),
    ("https://arxiv.org/abs/2401.01234v1", "2401.01234"),
    ("https://arxiv.org/pdf/2401.01234.pdf", "2401.01234"),
    ("hep-th/9901001", "hep-th/9901001"),
    ("arXiv:math.GT/0309136v1", "math.GT/0309136"),
    ("10.48550/arXiv.2401.01234", "2401.01234"),
])
def test_arxiv_ids_lose_versions_and_urls(raw, expected):
    assert identifiers.parse(raw) == Identifier("arxiv", expected)


@pytest.mark.parametrize("raw", ["", "   ", "hello world", "1234", "10.12/x"])
def test_garbage_is_not_an_identifier(raw):
    assert identifiers.parse(raw) is None


def test_internal_refs_are_recognised():
    ref = "sqa:01J9Z8Q6W2X3Y4Z5A6B7C8D9EF"
    assert identifiers.parse(ref) == Identifier("sqa", "01J9Z8Q6W2X3Y4Z5A6B7C8D9EF")


def test_title_aliases_ignore_case_accents_and_latex_braces():
    a = identifiers.title_alias("{BERT}: Pre-training of Deep Bidirectional Transformers")
    b = identifiers.title_alias("bert  pre-training of deep  bidirectional transformers")
    assert a == b == "title:bert pre training of deep bidirectional transformers"
    assert identifiers.title_alias("Über Prüfung") == "title:uber prufung"


def test_short_titles_get_no_alias():
    assert identifiers.title_alias("Intro") is None


def test_identifiers_are_found_in_first_page_text():
    text = "Proc. ICSE '24\nhttps://doi.org/10.1145/3597503.3639187\narXiv:2310.06770v2 [cs.SE] 5 Oct 2023"
    assert identifiers.find_in_text(text) == [
        Identifier("doi", "10.1145/3597503.3639187"),
        Identifier("arxiv", "2310.06770"),
    ]
