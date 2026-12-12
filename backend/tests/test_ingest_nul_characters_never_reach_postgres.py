"""Guard: some PDFs' text layers contain NUL characters, which PostgreSQL text/jsonb reject; the
ingest store strips them everywhere (strings, nested data) so such papers do not get stuck."""

from sqa_papers.ingest.store import nul_free


def test_nul_characters_are_stripped_from_strings_and_nested_data():
    assert nul_free("a\x00b") == "ab"
    assert nul_free({"x": ["c\x00", {"y": "\x00d"}], "n": 3}) == {"x": ["c", {"y": "d"}], "n": 3}
    assert nul_free(None) is None
