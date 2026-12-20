"""The API gzips what compresses (JSON: the Verify queue shrinks about 7:1, which a forwarded dev port
felt as seconds) and leaves PDFs, event streams and git packs as they are: pdf.js loads a PDF by byte
ranges only when the response is not encoded."""

from __future__ import annotations

from fastapi import Response
from fastapi.responses import StreamingResponse
from starlette.testclient import TestClient

from sqa_papers.api.app import create_app

QUOTE = "Search-based tools such as EvoSuite generate tests."
BIG = {"items": [{"id": n, "quote": QUOTE} for n in range(200)]}
PDF = b"%PDF-1.7 " + b"0" * 4096


def _client() -> TestClient:
    app = create_app(with_mcp=False)
    app.add_api_route("/api/__test/json", lambda: BIG)
    app.add_api_route("/api/__test/pdf", lambda: Response(PDF, media_type="application/pdf",
                                                          headers={"Accept-Ranges": "bytes"}))
    app.add_api_route("/api/__test/pack", lambda: Response(b"0" * 4096,
                                                           media_type="application/x-git-upload-pack-result"))
    app.add_api_route("/api/__test/events", lambda: StreamingResponse(iter([b"data: x\n\n" * 400]),
                                                                      media_type="text/event-stream"))
    return TestClient(app)


def test_json_responses_are_gzipped():
    res = _client().get("/api/__test/json", headers={"Accept-Encoding": "gzip"})
    assert res.headers.get("content-encoding") == "gzip"
    assert res.json() == BIG


def test_pdfs_event_streams_and_git_packs_are_sent_as_they_are():
    client = _client()
    for path in ("/api/__test/pdf", "/api/__test/pack", "/api/__test/events"):
        res = client.get(path, headers={"Accept-Encoding": "gzip"})
        assert "content-encoding" not in res.headers, path
    assert _client().get("/api/__test/pdf").headers["accept-ranges"] == "bytes"
