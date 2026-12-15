"""Guard (ADR 2 §3, §6): an HTML artefact is cited by element (``el:<id>``, or a generated key such as
``p.2`` for an element without an id) and what counts is the element's **static text**: scripts,
styles and templates dropped, blocks on their own lines, table cells joined with `` | ``. On a new
version, evidence follows the same id (a generated key by position and text): unchanged text moves
silently, changed text makes the claim ``changed`` (previous version kept), a vanished id is lost. An
element only the page's scripts fill is ``cannot_judge`` without asking the model. The validation report
names the element and that its static text was cited."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import claim, claim_on_sentence, setup, tool, verify
from writing_fakes import fakes  # noqa: F401

from sqa_papers import llm
from sqa_papers.sources.resolve import html
from sqa_papers.writing import link_check

PAGE = """<!doctype html><html><head><title>RQ1</title><style>p { color: red }</style></head><body>
<h2>Summary</h2>
<p id="intro">Pre<b>cision</b> is   0.87<script>document.write("9")</script>.</p>
<template><p id="hidden">never shown</p></template>
<table id="table-summary"><tr><th>RQ</th><th>F1</th></tr><tr><td>RQ1</td><td>0.91</td></tr></table>
<p>The test split has 500 items.</p>
<div id="chart"></div><script>chart("#chart")</script>
</body></html>"""


def _publish(s, page: str) -> dict:
    out = tool(s["token"], "publish_artefact", html=page, key="rq1")
    assert out.status_code == 200, out.text
    return out.json()["source"]


def _items(s, cid) -> dict:
    return {e["address"].split("#")[1]: e for e in claim(s["member"], s, cid)["evidence"]}


def test_the_static_text_drops_scripts_styles_and_templates_and_keys_every_block():
    ex = html.extract(PAGE)
    assert ex.text == "Summary\nPrecision is 0.87.\nRQ | F1\nRQ1 | 0.91\nThe test split has 500 items."
    texts = {e.key: ex.element_text(e) for e in ex.elements}
    assert texts["intro"] == "Precision is 0.87." and texts["table-summary"] == "RQ | F1\nRQ1 | 0.91"
    assert texts["h2.1"] == "Summary" and texts["p.1"] == "The test split has 500 items."
    assert texts["tr.2"] == "RQ1 | 0.91" and texts["chart"] == "" and "hidden" not in texts
    assert html.extract('<p id="p.1">x</p><p>y</p>').by_key["p.1-g"].tag == "p"  # no clash with an id


def test_element_evidence_follows_by_id_and_by_position(app, fakes):
    s = setup(app, fakes)
    v1 = _publish(s, PAGE)["head"]["version"]
    cid = claim_on_sentence(s, ["src:rq1#el:intro", "src:rq1#el:p.1"])
    items = _items(s, cid)
    assert items["el:intro"]["address"] == f"src:rq1@{v1}#el:intro"
    assert items["el:intro"]["text"] == "Precision is 0.87."
    assert items["el:intro"]["locator"]["kind"] == "element" and items["el:intro"]["locator"]["id"] == "intro"
    verify(s, cid)
    fingerprint = claim(s["member"], s, cid)["fingerprint"]

    moved = PAGE.replace("<h2>Summary</h2>", "<h2>Summary</h2><p>A new first paragraph.</p>")
    moved = moved.replace("is   0.87", "is 0.87")  # whitespace only
    _publish(s, moved)
    items = _items(s, cid)
    assert set(items) == {"el:intro", "el:p.2"} and items["el:p.2"]["text"] == "The test split has 500 items."
    after = claim(s["member"], s, cid)
    assert after["fingerprint"] == fingerprint and after["review"]["status"] == "verified"

    v3 = _publish(s, moved.replace("0.87", "0.79"))["head"]["version"]
    items = _items(s, cid)
    assert items["el:intro"]["text"] == "Precision is 0.79." and items["el:intro"]["version"] == v3
    assert items["el:intro"]["prev_selector"] == "el:intro" and items["el:intro"]["prev_version"]
    assert claim(s["member"], s, cid)["review"]["status"] == "changed"

    _publish(s, moved.replace('id="intro"', 'id="lead"'))
    items = _items(s, cid)
    assert items["el:intro"]["state"] == "lost" and items["el:p.2"]["state"] == "current"


def _no_model(*_a, **_k):
    raise AssertionError("the judge must not be asked about an element without static text")


def test_an_element_only_scripts_fill_cannot_be_judged(app, fakes, monkeypatch):
    s = setup(app, fakes)
    _publish(s, PAGE)
    cid = claim_on_sentence(s, ["src:rq1#el:chart"])
    monkeypatch.setattr(llm, "chat_completion", _no_model)
    result = link_check.check_claim(s["pid"], cid)
    assert result["verdict"] == "cannot_judge"
    assert result["items"][0]["reason"] == html.SCRIPT_RENDERED


def test_the_validation_report_names_the_element_and_its_static_text(app, fakes):
    s = setup(app, fakes)
    _publish(s, PAGE)
    claim_on_sentence(s, ["src:rq1#el:table-summary"])
    out = s["member"].get(f"/api/projects/{s['pid']}/validation-groups/report", params={"format": "md"})
    assert out.status_code == 200, out.text
    assert "element #table-summary, static text" in out.text
    assert "> RQ \\| F1\n" in out.text and "> RQ1 \\| 0.91" in out.text  # escaped: no table
