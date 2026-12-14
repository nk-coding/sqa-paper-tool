"""Guard (ADR 2 §3, §9 "Rendering"): a fetched page is never rendered as HTML. Its text layer (the
truth the viewer shows and the checker judges) is extracted with lxml: the main content's headings,
paragraphs, list items, table rows and preformatted text, without scripts, styles, navigation, forms,
embedded media or hidden elements, and without any markup. Plain text, Markdown, CSV and JSON become
blocks too. Passages are cited as blocks ``p:<n>``, sentences ``s:<n>`` and sections ``sec:<n>``; the
viewer gets the whole layer from the content route, the raw body only as an inert text/plain attachment."""
# ruff: noqa: F811

import types

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from sources_support import setup
from web_fetch_support import Answer, LocalServer, add_link, policy
from writing_fakes import fakes  # noqa: F401

from sqa_papers.sources import extract, fetch
from sqa_papers.sources.resolve import for_kind

PAGE = b"""<!doctype html><html><head><title>Vendor docs</title><style>p{color:red}</style>
<script>document.write('<p>injected</p>'); fetch('https://tracker.example/')</script></head>
<body><nav><a href="/">Home</a> | <a href="/about">About</a></nav>
<main><h1>Guide</h1>
<p onclick="steal()">The tool reports F1 on the test split. It runs <b>fast</b>!</p>
<img src="https://tracker.example/pixel.gif" alt="pixel"><iframe src="https://ads.example/"></iframe>
<h2>Limits</h2><ul><li>At most 10 MB.</li><li>No PDFs.</li></ul>
<table><tr><th>metric</th><th>value</th></tr><tr><td>F1</td><td>0.87</td></tr></table>
<pre>x = 1
y = 2</pre><div hidden>secret</div><p aria-hidden="true">also secret</p>
<form><input value="token"><button>Send</button></form>
<h1>Other</h1><p>Last words.</p></main><footer>Imprint</footer></body></html>"""


def _version(fmt: str, body: bytes):
    prepared = for_kind("web").prepare_body(body, fmt)
    ver = types.SimpleNamespace(id=f"t-{fmt}-{hash(body)}", text_layer=prepared.text_layer,
                                meta=prepared.meta, sha256="0" * 64)
    return ver, prepared


def test_html_keeps_the_main_text_and_drops_markup_scripts_and_chrome():
    ver, prepared = _version("html", PAGE)
    text = extract.Layer(prepared.text_layer).text
    assert prepared.meta["title"] == "Vendor docs" and prepared.format == "html"
    for gone in ("<", "injected", "tracker", "color:red", "Home", "secret", "token", "Send", "Imprint",
                 "pixel", "steal"):
        assert gone not in text, gone
    assert text.split("\n\n") == ["Guide", "The tool reports F1 on the test split. It runs fast!", "Limits",
                                  "At most 10 MB.", "No PDFs.", "metric | value", "F1 | 0.87",
                                  "x = 1\ny = 2", "Other", "Last words."]
    resolver = for_kind("web")
    assert resolver.resolve(ver, "s:3").text == "It runs fast!"
    assert resolver.resolve(ver, "p:7").text == "F1 | 0.87"
    limits = resolver.resolve(ver, "sec:2")
    assert limits.text.startswith("Limits") and limits.text.endswith("y = 2")
    assert limits.locator == {"kind": "passage", "unit": "sec", "first": 2, "last": 2,
                              "start": text.index("Limits"), "end": text.index("y = 2") + 5,
                              "sentences": [4, 9]}
    assert [p["no"] for p in resolver.pieces(resolver.resolve(ver, "p:2"))] == [2, 3]
    with pytest.raises(Exception, match="outside the page"):
        resolver.resolve(ver, "p:99")
    with pytest.raises(Exception, match="no lines selector"):
        resolver.resolve(ver, "L1")


@pytest.mark.parametrize(("fmt", "body", "blocks"), [
    ("text", b"First paragraph.\nstill first.\n\nSecond one.\n", ["First paragraph.\nstill first.",
                                                                  "Second one."]),
    ("markdown", b"# Title\n\nSome *text*.\n\nSub\n---\n\n```\ncode\n\nmore\n```\n",
     ["Title", "Some *text*.", "Sub", "code\nmore"]),
    ("csv", b"metric,value\nF1,0.87\n\n\"a,b\",2\n", ["metric, value", "F1, 0.87", "a,b, 2"]),
    ("json", b'{"rq1": {"f1": 0.87}}', ["{", '"rq1": {', '"f1": 0.87', "}", "}"]),
])
def test_text_formats_become_blocks(fmt, body, blocks):
    _ver, prepared = _version(fmt, body)
    assert [b["text"].strip() for b in prepared.text_layer] == blocks


def test_the_viewer_gets_the_layer_and_the_raw_body_only_as_an_attachment(app, fakes, monkeypatch):
    srv = LocalServer()
    srv.answers["/docs"] = Answer(200, PAGE)
    monkeypatch.setattr(fetch, "policy", lambda: policy(srv))
    try:
        s = setup(app, fakes)
        detail = add_link(s["member"], s["pid"], srv.url("/docs"))
    finally:
        srv.close()
    base = f"/api/projects/{s['pid']}/sources/{detail['key']}"
    content = s["member"].get(f"{base}/content").json()
    layer = content["layer"]
    assert layer["title"] == "Vendor docs" and layer["format"] == "html"
    assert layer["blocks"][0] == {"no": 1, "key": "p:1", "level": 1, "start": 0, "end": 5, "text": "Guide",
                                  "sentences": [{"no": 1, "start": 0, "end": 5}]}
    assert layer["sections"][1] == {"no": 2, "first": 3, "last": 8}
    span = s["member"].get(f"{base}/content", params={"selector": "s:2"}).json()
    assert "layer" not in span and span["text"] == "The tool reports F1 on the test split."
    assert span["address"] == f"src:{detail['key']}@{detail['versions'][0]['version']}#s:2"

    raw = s["member"].get(f"{base}/versions/v1/raw")
    assert raw.status_code == 200 and raw.content == PAGE
    assert raw.headers["content-type"].startswith("text/plain")
    assert raw.headers["content-disposition"].startswith("attachment")
    assert raw.headers["x-content-type-options"] == "nosniff" and "sandbox" in raw.headers[
        "content-security-policy"]


def test_the_checker_labels_a_web_item_with_its_host_and_fetch_date():
    from sqa_papers.writing import link_check

    item = {"type": "source", "key": "E2", "kind": "web", "name": "Vendor docs", "selector": "s:3",
            "label": "s:3", "url": "https://docs.example.org/guide",
            "fetched_at": "2026-12-14T10:00:00+00:00", "judge_text": "It runs fast!"}
    label = "[E2] (web, docs.example.org, fetched 2026-12-14, s:3)"
    assert link_check._candidate(item) == f"{label}\nIt runs fast!"
