"""A paper whose embedding endpoint refused one passage still becomes ready, keeps the other vectors,
records "n of N passages searchable" in papers.metadata.ingest.embedding and is found by search
(the keyword arms cover the passage without vector)."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

import functools
import json
import uuid

import httpx
from db_fixtures import override, temp_db  # noqa: F401
from pdf_writer import stacked, text_pdf

from sqa_papers import blobs, db, llm_mock
from sqa_papers.access import search
from sqa_papers.ingest import embed, handlers, pipeline

TOPICS = ["harbour cranes", "glacier melt", "zeppelin flights", "coral reefs"]


def _pdf() -> bytes:
    pages = []
    for topic in TOPICS:
        lines = [f"Sentence {i} reports on {topic} measured in the field campaign." for i in range(30)]
        if topic == "coral reefs":
            lines[15] = "Sentence 15 notes an albatross nesting beside the coral reefs."
        pages.append(stacked(50, 60, lines, 11))
    return text_pdf(pages, fontsize=9)


def _endpoint(request: httpx.Request) -> httpx.Response:
    inputs = json.loads(request.content)["input"]
    if any("albatross" in t for t in inputs):
        return httpx.Response(400, json={"error": "input rejected"})
    data = [{"index": i, "embedding": v} for i, v in enumerate(llm_mock.embed(inputs))]
    return httpx.Response(200, json={"data": data})


def _queued_file() -> tuple[str, str]:
    sha = blobs.put(_pdf())
    with db.connection() as conn:
        paper = conn.execute("INSERT INTO papers (ref, title, state) "
                             "VALUES (%s, 'Field notes', 'pdf_uploaded') RETURNING id",
                             (f"sqa:{uuid.uuid4().hex[:12]}",)).fetchone()
        file = conn.execute("INSERT INTO paper_files (paper_id, sha256, size, version, status) "
                            "VALUES (%s, %s, 1, 1, 'queued') RETURNING id", (paper["id"], sha)).fetchone()
    return str(paper["id"]), str(file["id"])


def test_a_paper_with_some_failed_chunks_is_searchable_and_reports_n_of_n(temp_db, monkeypatch):
    monkeypatch.setenv("GROBID_URL", "http://127.0.0.1:9")  # nothing listens there
    monkeypatch.setenv("EMBED_MODEL", "test-embed")
    monkeypatch.setenv("LLM_VISION_MODEL", "")
    monkeypatch.setattr(pipeline.docling_extract, "extract", lambda *_a, **_k: None)
    monkeypatch.setattr(pipeline, "embed_texts",
                        functools.partial(embed.embed_texts, transport=httpx.MockTransport(_endpoint)))
    paper_id, file_id = _queued_file()

    handlers.ingest_file({"file_id": file_id})

    with db.connection() as conn:
        paper = conn.execute("SELECT state, metadata FROM papers WHERE id = %s", (paper_id,)).fetchone()
        vectors = conn.execute("SELECT count(*) AS n, count(embedding) AS embedded FROM chunks "
                               "WHERE file_id = %s", (file_id,)).fetchone()
    report = paper["metadata"]["ingest"]["embedding"]
    assert paper["state"] == "ready"
    assert vectors["n"] > 2 and report["total"] == vectors["n"]
    assert report["embedded"] == vectors["embedded"] == vectors["n"] - 1 and len(report["failed"]) == 1
    assert any("without vector" in w for w in paper["metadata"]["ingest"]["warnings"])

    with override(embed_model="test-embed"), db.connection() as conn:
        hits = search.search_file(conn, file_id, "albatross nesting", k=5)
        dense = search.search_file(conn, file_id, "glacier melt", k=5)
    assert "albatross" in hits[0]["text"]
    assert any("glacier" in h["text"] for h in dense)
