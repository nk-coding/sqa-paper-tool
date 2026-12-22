"""Guard (ADR 2 §1, §3): a code file fetched as a web link is cited by lines like an uploaded one. A code
content type (``text/x-*``, ``application/javascript`` …) or ``text/plain`` at a URL naming a code file
(``raw.githubusercontent.com/…/eval.py``) makes a ``code`` version: ``L<a>-L<b>`` selectors, its whole
span, search units and viewer are lines, and cited lines follow a refetch through the line diff. Plain-text
links take ``L`` selectors too; an HTML page does not. Evidence by passages stays valid: a link first
fetched as prose (``s:<n>``) keeps following when a refetch brings a code version."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from sources_support import claim, claim_on_sentence, setup, tool, verify
from web_fetch_support import Answer, LocalServer, add_link, policy, run_fetch
from writing_fakes import fakes  # noqa: F401

from sqa_papers.sources import fetch

PY = b'"""Evaluate the model."""\n\nimport json\n\n# Compute F1. Then print it.\ndef f1(p, r):\n' \
     b"    return 2 * p * r / (p + r)\n"
PLAIN = {"Content-Type": "text/plain; charset=utf-8"}


@pytest.fixture
def web(app, fakes, monkeypatch):
    srv = LocalServer()
    monkeypatch.setattr(fetch, "policy", lambda: policy(srv))
    yield setup(app, fakes), srv
    srv.close()


@pytest.mark.parametrize(("path", "ctype", "fmt"), [
    ("/org/repo/main/eval.py", "text/plain", "code"), ("/run", "text/x-python", "code"),
    ("/app.js", "application/javascript", "code"), ("/Makefile", "text/plain", "code"),
    ("/infra/main.tf", "text/plain", "code"), ("/CMakeLists.txt", "text/plain", "code"),
    ("/notes.txt", "text/plain", "text"), ("/README.md", "text/plain", "markdown"),
    ("/data.json", "text/plain", "json"), ("/page", "text/html", "html"),
])
def test_code_is_recognised_by_content_type_or_file_name(web, path, ctype, fmt):
    _s, srv = web
    srv.answers[path] = Answer(200, b"x = 1\n", {"Content-Type": ctype})
    assert fetch.fetch(srv.url(path), policy(srv)).format == fmt


def _content(s, key, selector=None):
    got = s["member"].get(f"/api/projects/{s['pid']}/sources/{key}/content",
                          params={"selector": selector} if selector else {})
    return got


def test_a_fetched_python_file_is_read_and_cited_by_lines(web):
    s, srv = web
    srv.answers["/org/repo/main/eval.py"] = Answer(200, PY, PLAIN)
    detail = add_link(s["member"], s["pid"], srv.url("/org/repo/main/eval.py"))
    key, meta = detail["key"], detail["versions"][0]["meta"]
    assert (detail["kind"], detail["format"], meta["language"]) == ("web", "code", "python")
    whole = _content(s, key).json()
    assert whole["text"] == PY.decode().rstrip("\n") and whole["locator"]["kind"] == "lines"
    assert whole["layer"]["line_text"] == whole["text"] and whole["layer"]["language"] == "python"
    span = _content(s, key, "L6-L7").json()
    assert span["text"] == "def f1(p, r):\n    return 2 * p * r / (p + r)"
    read = tool(s["token"], "read_source", source=key, selector="L6-L7").json()
    assert [line["no"] for line in read["lines"]] == [6, 7] and read["address"].endswith("#L6-L7")
    found = tool(s["token"], "search_sources", query="return", source=key).json()
    assert [h["selector"] for h in found["hits"]] == ["L7"]

    cid = claim_on_sentence(s, [f"src:{key}#L6-L7"])
    verify(s, cid)
    fingerprint = claim(s["member"], s, cid)["fingerprint"]
    srv.answers["/org/repo/main/eval.py"] = Answer(200, b"# Licence: MIT\n" + PY, PLAIN)
    asked = s["member"].post(f"/api/projects/{s['pid']}/sources/{key}/refetch")
    assert asked.status_code == 202 and run_fetch(asked.json()["id"])["new_version"]
    (item,) = [e for e in claim(s["member"], s, cid)["evidence"] if e["type"] == "source"]
    assert item["selector"] == "L7-L8" and item["version_seq"] == 2
    after = claim(s["member"], s, cid)
    assert after["fingerprint"] == fingerprint and after["review"]["status"] == "verified"


def test_plain_text_takes_lines_and_html_does_not(web):
    s, srv = web
    srv.answers["/notes.txt"] = Answer(200, b"First line.\nSecond line.\n\nThird.\n", PLAIN)
    srv.answers["/page"] = Answer(200, b"<p>One. Two.</p>")
    text_key = add_link(s["member"], s["pid"], srv.url("/notes.txt"))["key"]
    html_key = add_link(s["member"], s["pid"], srv.url("/page"))["key"]
    assert _content(s, text_key, "L2").json()["text"] == "Second line."
    assert _content(s, text_key).json()["layer"]["line_text"] == "First line.\nSecond line.\n\nThird."
    assert _content(s, html_key).json()["layer"]["line_text"] is None
    assert _content(s, text_key, "s:2").json()["text"] == "Second line."  # passages as before
    refused = _content(s, html_key, "L1")
    assert refused.status_code == 422 and "cited by passages" in refused.json()["detail"]


def test_a_link_first_fetched_as_prose_keeps_its_passage_evidence(web, monkeypatch):
    s, srv = web
    monkeypatch.setattr(fetch, "is_code_path", lambda path: False)  # how a .py link was fetched before
    srv.answers["/eval.py"] = Answer(200, PY, PLAIN)
    detail = add_link(s["member"], s["pid"], srv.url("/eval.py"))
    key = detail["key"]
    assert detail["format"] == "text"
    cid = claim_on_sentence(s, [f"src:{key}#s:3"])
    assert _content(s, key, "s:3").json()["text"] == "# Compute F1."
    monkeypatch.undo()
    monkeypatch.setattr(fetch, "policy", lambda: policy(srv))
    srv.answers["/eval.py"] = Answer(200, PY + b"\nprint(f1(0.5, 0.5))\n", PLAIN)
    asked = s["member"].post(f"/api/projects/{s['pid']}/sources/{key}/refetch")
    assert run_fetch(asked.json()["id"])["new_version"]
    assert s["member"].get(f"/api/projects/{s['pid']}/sources/{key}").json()["format"] == "code"
    (item,) = [e for e in claim(s["member"], s, cid)["evidence"] if e["type"] == "source"]
    assert (item["selector"], item["state"], item["text"]) == ("s:3", "current", "# Compute F1.")
