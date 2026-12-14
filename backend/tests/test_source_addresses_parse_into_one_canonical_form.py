"""Guard (ADR 2 §2): one parser reads source addresses for every caller. ``src:<key>@<version>#<selector>``
and the ``file:<path>`` alias parse into key/path, version and a canonical selector (so equal spans
have equal selectors), and malformed addresses are refused with a 422 instead of being guessed at."""

import pytest

from sqa_papers.access.common import AccessError
from sqa_papers.sources import address


@pytest.mark.parametrize(("text", "scheme", "target", "version", "selector"), [
    ("src:eval-py@3f2a9c1b04de#L10-L42", "src", "eval-py", "3f2a9c1b04de", "L10-L42"),
    ("src:eval-py#L10-42", "src", "eval-py", None, "L10-L42"),
    ("src:eval-py@v3#L7-L7", "src", "eval-py", "v3", "L7"),
    ("src:notes-rq1", "src", "notes-rq1", None, ""),
    ("SRC:notes-rq1#p:2-p:3", "src", "notes-rq1", None, "p:2-3"),
    ("file:code/eval.py#L3", "file", "code/eval.py", None, "L3"),
    ("file:/code/eval.py@a1b2c3d4#L3-L4", "file", "code/eval.py", "a1b2c3d4", "L3-L4"),
    ("file:data/run@home.log#L1", "file", "data/run@home.log", None, "L1"),
    ("src:results-csv#row:3-7", "src", "results-csv", None, "row:3-7"),
    ("src:results-csv#cell:4:f1", "src", "results-csv", None, "cell:4:f1"),
    ("src:metrics-json#key:/rq1/precision", "src", "metrics-json", None, "key:/rq1/precision"),
    ("src:fig-ablation#rect:120,40,380,220", "src", "fig-ablation", None, "rect:120,40,380,220"),
    ("src:rq1-explorer#el:table-summary", "src", "rq1-explorer", None, "el:table-summary"),
])
def test_addresses_parse_into_target_version_and_canonical_selector(text, scheme, target, version, selector):
    parsed = address.parse(text)
    got = (parsed.scheme, parsed.target, parsed.version, parsed.selector)
    assert got == (scheme, target, version, selector)
    assert address.is_source_address(text)


@pytest.mark.parametrize("text", [
    "src:Eval_py#L1", "src:eval-py@zz#L1", "src:eval-py#L5-L2", "src:eval-py#L0", "src:eval-py#line 3",
    "src:eval-py#rect:5,5,1,1", "src:eval-py#key:rq1", "file:#L1", "file:../secret#L1", "arxiv:2401.1#s:3",
])
def test_malformed_addresses_are_refused_not_guessed(text):
    with pytest.raises(AccessError) as err:
        address.parse(text)
    assert err.value.status == 422


def test_the_stored_form_carries_twelve_hex_digits_of_the_version():
    sha = "3f2a9c1b04de" + "0" * 52
    assert address.format_address("eval-py", sha, "L10-L42") == "src:eval-py@3f2a9c1b04de#L10-L42"
    assert address.format_address("eval-py", sha) == "src:eval-py@3f2a9c1b04de"
    assert address.join("src:eval-py", "L3") == "src:eval-py#L3"
    assert address.join("src:eval-py#L3", "L9") == "src:eval-py#L3"
    assert not address.is_source_address("arxiv:2401.01234#s:3")


def test_selectors_name_the_locator_kinds_viewers_focus_on():
    assert address.parse_selector("L10-L42") == {"kind": "lines", "start": 10, "end": 42}
    assert address.parse_selector("col:f1") == {"kind": "rows", "cols": ["f1"]}
    assert address.parse_selector("cell:4:2") == {"kind": "rows", "start": 4, "end": 4, "cols": [2]}
    assert address.parse_selector("s:14")["kind"] == "passage"
    assert address.parse_selector("rect:1,2,3,4") == {"kind": "rect", "rects": [[1, 2, 3, 4]], "unit": "px"}
    assert address.parse_selector("") == {"kind": "whole"}
