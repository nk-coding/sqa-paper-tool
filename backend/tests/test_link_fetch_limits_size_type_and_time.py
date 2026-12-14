"""Guard (ADR 2 §9 "Limits", §1): a fetch takes at most 20 s in total, a body of at most 10 MB counted
after decompression (a gzip bomb stops at the limit), and only the content types of ADR 2 §1 (HTML,
plain text, Markdown, CSV, JSON); a PDF is refused with "add it as a paper". Error statuses and the
admin switch answer with a reason instead of a version."""

import gzip
import time

import pytest
from web_fetch_support import Answer, LocalServer, policy

from sqa_papers.sources import fetch

MB = 1024 * 1024


@pytest.fixture
def server():
    srv = LocalServer()
    yield srv
    srv.close()


def _failure(server, path: str, answer: Answer, **kw) -> fetch.FetchError:
    server.answers[path] = answer
    with pytest.raises(fetch.FetchError) as caught:
        fetch.fetch(server.url(path), policy(server, **kw))
    return caught.value


def test_a_gzip_body_is_decoded_and_a_gzip_bomb_stops_at_the_limit(server):
    text = b"<p>Compressed page.</p>"
    server.answers["/gz"] = Answer(200, gzip.compress(text), {"Content-Type": "text/html",
                                                              "Content-Encoding": "gzip"})
    assert fetch.fetch(server.url("/gz"), policy(server)).body == text

    bomb = gzip.compress(b"\0" * (11 * MB))
    assert len(bomb) < 100_000
    zipped = {"Content-Type": "text/plain", "Content-Encoding": "gzip"}
    err = _failure(server, "/bomb", Answer(200, bomb, zipped))
    assert err.code == "too_large" and "10 MB" in err.detail


def test_a_body_over_the_limit_is_refused(server):
    err = _failure(server, "/big", Answer(200, b"a" * (2 * MB + 1), {"Content-Type": "text/plain"}),
                   max_bytes=2 * MB)
    assert err.code == "too_large"
    declared = _failure(server, "/declared", Answer(200, b"short", {"Content-Type": "text/plain",
                                                                    "Content-Length": str(11 * MB)}))
    assert declared.code == "too_large"


@pytest.mark.parametrize(("ctype", "body", "code"), [
    ("application/pdf", b"%PDF-1.7 ...", "pdf"), ("application/octet-stream", b"%PDF-1.4 ...", "pdf"),
    ("image/png", b"\x89PNG....", "unsupported"), ("application/zip", b"PK..", "unsupported"),
    ("", b"no type", "unsupported"),
])
def test_only_the_text_content_types_are_kept_and_a_pdf_is_a_paper(server, ctype, body, code):
    err = _failure(server, "/x", Answer(200, body, {"Content-Type": ctype} if ctype else {}))
    assert err.code == code
    if code == "pdf":
        assert "add it as a paper" in err.detail


@pytest.mark.parametrize(("path", "ctype", "fmt"), [
    ("/a.html", "text/html; charset=utf-8", "html"), ("/b", "text/plain", "text"),
    ("/README.md", "text/plain", "markdown"), ("/c", "text/markdown", "markdown"),
    ("/d.csv", "text/csv", "csv"), ("/e", "application/json", "json"), ("/f.json", "text/plain", "json"),
    ("/g", "application/xhtml+xml", "html"),
])
def test_the_formats_come_from_the_content_type(server, path, ctype, fmt):
    server.answers[path] = Answer(200, b"x", {"Content-Type": ctype})
    assert fetch.fetch(server.url(path), policy(server)).format == fmt


def test_the_whole_fetch_takes_at_most_its_time(server):
    started = time.monotonic()
    err = _failure(server, "/slow", Answer(200, b"late", {"Content-Type": "text/plain"},
                                          before=lambda: time.sleep(1.5)), total_seconds=0.5)
    assert err.code == "timeout" and time.monotonic() - started < 1.4


def test_error_statuses_and_the_switch_answer_with_a_reason(server):
    assert _failure(server, "/gone", Answer(404, b"no")).code == "http"
    assert _failure(server, "/loc", Answer(302, b"", {})).code == "http"
    off = _failure(server, "/any", Answer(200, b"x"), enabled=False)
    assert off.code == "disabled" and off.detail == "fetching is disabled on this server"
