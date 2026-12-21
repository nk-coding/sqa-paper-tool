"""ADR 12 §5: a reference of an analysed paper is matched to the project's own papers by DOI, then
arXiv id, then normalised title with a year at most one apart, from the project's rows alone (no network);
a generic short title matches nothing. A marker reads on its own: "[43," of a printed list is "[43]"."""

from __future__ import annotations

import socket

import pytest

from sqa_papers.access.references import ProjectPapers, marker_label

ROWS = [
    {"id": "p1", "ref": "doi:10.1145/1", "title": "EvoSuite: automatic test suite generation", "year": 2011,
     "doi": "10.1145/1", "arxiv_id": None},
    {"id": "p2", "ref": "arxiv:2302.06527", "title": "An empirical evaluation of LLMs for test generation",
     "year": 2023, "doi": None, "arxiv_id": "2302.06527v2"},
    {"id": "p3", "ref": "sqa:X", "title": "Large Language Models are Few-shot Testers", "year": 2022,
     "doi": None, "arxiv_id": None},
    {"id": "p4", "ref": "sqa:Y", "title": "Testing", "year": 2020, "doi": None, "arxiv_id": None},
]


class _Conn:
    def execute(self, _sql, _params):
        return self

    def fetchall(self):
        return ROWS


@pytest.fixture
def papers(monkeypatch):
    def no_network(*_a, **_k):
        raise AssertionError("matching must not open a connection")
    monkeypatch.setattr(socket, "socket", no_network)
    return ProjectPapers(_Conn(), "project")


def test_a_reference_is_found_by_doi_then_arxiv_then_title_and_year(papers):
    assert papers.match({"doi": "https://doi.org/10.1145/1", "title": "Something else"})["paper_id"] == "p1"
    hit = papers.match({"arxiv": "arXiv:2302.06527", "title": "Other"})
    assert (hit["paper_id"], hit["how"]) == ("p2", "arxiv")
    hit = papers.match({"title": "Large language models are few-shot testers.", "year": 2023})
    assert (hit["paper_id"], hit["how"]) == ("p3", "title")


def test_a_far_year_a_short_title_or_an_unknown_work_matches_nothing(papers):
    assert papers.match({"title": "Large Language Models are Few-shot Testers", "year": 2015}) is None
    assert papers.match({"title": "Testing", "year": 2020}) is None
    assert papers.match({"title": "A work the project does not hold", "doi": "10.9/none"}) is None
    assert papers.match(None) is None


def test_a_marker_reads_on_its_own():
    assert [marker_label(m) for m in ("[43,", "46,", "42]", "[7]", "[3-5]", "(Smith et al., 2020")] == [
        "[43]", "[46]", "[42]", "[7]", "[3-5]", "Smith et al., 2020"]
