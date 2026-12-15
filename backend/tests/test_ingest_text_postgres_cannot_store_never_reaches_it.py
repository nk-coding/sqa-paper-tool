"""Guard: PostgreSQL text and jsonb hold neither NUL nor an unpaired UTF-16 surrogate, and some
PDFs' text layers carry both. The ingest store takes them out everywhere (strings, nested data, jsonb
keys), so such a paper is stored without them instead of failing its ingest job and staying in
``processing`` for good -- nothing re-ingests a paper on its own."""

from sqa_papers.ingest.store import pg_safe


def test_nul_characters_are_stripped_from_strings_and_nested_data():
    assert pg_safe("a\x00b") == "ab"
    assert pg_safe({"x": ["c\x00", {"y": "\x00d"}], "n": 3}) == {"x": ["c", {"y": "d"}], "n": 3}
    assert pg_safe(None) is None


def test_a_lone_surrogate_is_replaced_so_the_text_still_encodes_as_utf8():
    # What psycopg does with the value; before this it raised "surrogates not allowed".
    assert pg_safe("Bio\ud83dgraphy").encode("utf-8") == "Bio�graphy".encode()


def test_a_lone_surrogate_is_replaced_not_dropped_so_offsets_still_line_up():
    assert len(pg_safe("Bio\ud83dgraphy")) == len("Bio\ud83dgraphy")


def test_surrogates_go_from_nested_data_and_from_jsonb_keys():
    assert pg_safe({"k\ud800": ["v\udfff"]}) == {"k�": ["v�"]}


def test_characters_outside_the_basic_plane_are_kept():
    # One code point in Python, not a surrogate pair, so there is nothing to replace.
    assert pg_safe("done 🎉") == "done 🎉"
