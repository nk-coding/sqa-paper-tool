"""Guard (ADR 2 §1, §9): data sources are parsed, never executed, under limits. CSV/TSV ≤ 50 MB with
fields ≤ 1 MB and ≤ 2 M data rows; JSON ≤ 20 MB nesting ≤ 64 levels (also far deeper input fails
cleanly, without a crash); logs ≤ 20 MB; NUL bytes and non-UTF-8 text are refused. Following stays
cheap on long inputs: rows and lines map through prefix, suffix and a bounded diff."""

import json

import pytest

from sqa_papers.access.common import AccessError
from sqa_papers.sources.resolve import data, jsondoc, seqmap, table

RESOLVER = data.DataResolver()


def _refused(payload: bytes, name: str) -> AccessError:
    with pytest.raises(AccessError) as caught:
        RESOLVER.prepare(payload, name)
    return caught.value


def test_files_over_their_format_limit_are_refused():
    assert _refused(b"a" * (50 * 2**20 + 1), "big.csv").status == 413
    assert _refused(b" " * (20 * 2**20 + 1), "big.json").status == 413
    assert _refused(b"x" * (20 * 2**20 + 1), "big.log").status == 413
    assert _refused(b"{}", "notes.xlsx").status == 422


def test_a_csv_field_over_one_megabyte_and_too_many_rows_are_refused(monkeypatch):
    field = b"a,b\n" + b"x," + b"y" * (2**20 + 10) + b"\n"
    assert "1 MB" in _refused(field, "wide.csv").detail
    assert RESOLVER.prepare(b"a,b\n" + b"x," + b"y" * (2**20 - 10) + b"\n", "ok.csv").meta["rows"] == 1
    monkeypatch.setattr(table, "MAX_ROWS", 3)
    assert _refused(b"h\n1\n2\n3\n4\n", "long.csv").status == 413
    assert RESOLVER.prepare(b"h\n1\n2\n3\n", "long.csv").meta["rows"] == 3


def test_json_deeper_than_64_levels_is_refused():
    assert RESOLVER.prepare(("[" * 64 + "]" * 64).encode(), "ok.json").meta["type"] == "array"
    assert "64" in _refused(("[" * 65 + "]" * 65).encode(), "deep.json").detail
    assert "64" in _refused(('{"a":' * 200_000 + "1" + "}" * 200_000).encode(), "bomb.json").detail
    assert "line 1" in _refused(b'{"a": }', "broken.json").detail


def test_binary_and_non_utf8_input_is_refused():
    for name in ("t.csv", "t.json", "t.log"):
        assert _refused(b"a,b\n\x00\x01,2\n", name).status == 422
    assert "UTF-8" in _refused("a,b\nä,1\n".encode("latin-1"), "t.csv").detail
    assert "UTF-8" in _refused("ä\n".encode("latin-1"), "t.log").detail


def test_the_csv_shape_sniffs_the_delimiter_and_skips_blank_lines():
    meta = RESOLVER.prepare("﻿model;f1\n\nours;0,70\nbert;0,68\n".encode(), "semi.csv").meta
    assert (meta["delimiter"], meta["header"], meta["rows"]) == (";", ["model", "f1"], 2)
    assert RESOLVER.prepare(b"a,b\tc\n1,2\t3\n", "t.tsv").meta["header"] == ["a,b", "c"]


def test_json_pointers_follow_rfc_6901():
    doc = {"a/b": {"m~n": [10, 20]}, "": 1}
    assert jsondoc.lookup(doc, "/a~1b/m~0n/1") == 20
    assert jsondoc.lookup(doc, "/") == 1
    for bad in ("/a~1b/m~0n/2", "/a~1b/m~0n/01", "/x"):
        with pytest.raises(AccessError):
            jsondoc.lookup(doc, bad)
    assert jsondoc.digest({"b": 1, "a": [1, 2]}) == jsondoc.digest(json.loads('{"a":[1,2],"b":1}'))


def test_long_sequences_map_through_prefix_suffix_and_a_bounded_diff(monkeypatch):
    old = list(range(1000))
    grown = [-1, *old[:500], -2, *old[500:]]
    mapping = seqmap.blocks(old, grown)
    assert [seqmap.position(mapping, i) for i in (0, 499, 500, 999)] == [1, 500, 502, 1001]
    edited = [*old[:10], 77, *old[11:]]
    assert seqmap.position(seqmap.blocks(old, edited), 10) == 10  # edited in place: maps
    assert seqmap.position(seqmap.blocks(old, old[:5] + old[6:]), 5) is None  # deleted: lost
    monkeypatch.setattr(seqmap, "MAX_DIFF", 10)  # past it, the middle is aligned greedily
    both_ends = [-1, *old[:600], 5000, 5001, *old[601:], -2]  # a row inserted, one edited, one appended
    mapping = seqmap.blocks(old, both_ends)
    assert [seqmap.position(mapping, i) for i in (0, 599, 600, 601, 999)] == [1, 600, 601, 603, 1001]
    shorter = [*old[:300], *old[310:]]
    assert [seqmap.position(seqmap.blocks(old, shorter), i) for i in (299, 305, 310)] == [299, None, 300]
