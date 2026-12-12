"""Guards for metadata parsers (arXiv Atom, Crossref JSON) and PDF range handling — no network."""

import pytest

from sqa_papers import blobs, metadata

ATOM = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2310.06770v2</id>
    <published>2023-10-10T17:59:01Z</published>
    <title>SWE-bench: Can Language Models Resolve
      Real-World GitHub Issues?</title>
    <summary>  Language models have outpaced our ability to evaluate them.  </summary>
    <author><name>Carlos E. Jimenez</name></author>
    <author><name>John Yang</name></author>
    <arxiv:doi>10.48550/arXiv.2310.06770</arxiv:doi>
  </entry>
</feed>"""


def test_arxiv_atom_is_parsed_into_paper_fields():
    meta = metadata.parse_arxiv_atom(ATOM)
    assert meta["title"] == "SWE-bench: Can Language Models Resolve Real-World GitHub Issues?"
    assert meta["authors"] == [{"name": "Carlos E. Jimenez"}, {"name": "John Yang"}]
    assert meta["year"] == 2023
    assert meta["abstract"].startswith("Language models")


def test_an_empty_arxiv_feed_means_not_found():
    assert metadata.parse_arxiv_atom(b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>') is None


def test_crossref_message_is_parsed_and_jats_stripped():
    msg = {
        "DOI": "10.1145/3597503.3639187",
        "title": ["Large Language Models for Test Generation"],
        "author": [{"given": "Ada", "family": "Lovelace", "ORCID": "https://orcid.org/0000-0001-2345-6789"}],
        "published-print": {"date-parts": [[2024, 4]]},
        "container-title": ["Proceedings of ICSE"],
        "abstract": "<jats:p>We study <jats:italic>tests</jats:italic>.</jats:p>",
    }
    meta = metadata.parse_crossref(msg)
    assert meta["authors"] == [{"name": "Ada Lovelace", "orcid": "0000-0001-2345-6789"}]
    assert meta["year"] == 2024 and meta["venue"] == "Proceedings of ICSE"
    assert meta["abstract"] == "We study tests ."
    assert meta["doi"] == "10.1145/3597503.3639187"


@pytest.mark.parametrize("header, expected", [
    (None, None), ("bytes=0-99", (0, 99)), ("bytes=900-", (900, 999)), ("bytes=-100", (900, 999)),
    ("bytes=500-5000", (500, 999)),
])
def test_pdf_ranges_are_parsed_for_pdfjs(header, expected):
    assert blobs.parse_range(header, 1000) == expected


def test_an_unsatisfiable_range_is_refused():
    with pytest.raises(ValueError):
        blobs.parse_range("bytes=2000-", 1000)


def test_blob_paths_refuse_anything_but_a_digest():
    with pytest.raises(ValueError):
        blobs.path_for("../../etc/passwd")
