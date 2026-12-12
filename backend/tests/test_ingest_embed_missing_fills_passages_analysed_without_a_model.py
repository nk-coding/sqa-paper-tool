"""Guard: ``sqa-papers embed-missing`` gives vectors to passages analysed while ``EMBED_MODEL`` was off,
leaves vectors that exist alone, refreshes the paper's "n of N passages searchable" summary, and
refuses to run without an embedding model."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

import functools
import json

import httpx
import pytest
from db_fixtures import temp_db  # noqa: F401
from test_ingest_a_partly_embedded_paper_stays_searchable_and_reports_n_of_n import _queued_file

from sqa_papers import cli, db, llm_mock
from sqa_papers.ingest import backfill, embed, handlers, pipeline


def _endpoint(seen: list[int], request: httpx.Request) -> httpx.Response:
    inputs = json.loads(request.content)["input"]
    seen.append(len(inputs))
    data = [{"index": i, "embedding": v} for i, v in enumerate(llm_mock.embed(inputs))]
    return httpx.Response(200, json={"data": data})


def _counts(paper_id: str) -> dict:
    with db.connection() as conn:
        return conn.execute("SELECT count(*) AS n, count(embedding) AS embedded FROM chunks "
                            "WHERE paper_id = %s", (paper_id,)).fetchone()


def test_passages_without_vector_get_one_and_the_summary_follows(temp_db, monkeypatch):
    monkeypatch.setenv("GROBID_URL", "http://127.0.0.1:9")  # nothing listens there
    monkeypatch.setenv("EMBED_MODEL", "")
    monkeypatch.setenv("LLM_VISION_MODEL", "")
    monkeypatch.setattr(pipeline.docling_extract, "extract", lambda *_a, **_k: None)
    paper_id, file_id = _queued_file()
    handlers.ingest_file({"file_id": file_id})
    assert _counts(paper_id)["embedded"] == 0

    seen: list[int] = []
    monkeypatch.setenv("EMBED_MODEL", "test-embed")
    monkeypatch.setattr(backfill, "embed_texts", functools.partial(
        embed.embed_texts, transport=httpx.MockTransport(functools.partial(_endpoint, seen))))
    assert cli.main(["embed-missing"]) == 0
    counts = _counts(paper_id)
    assert counts["n"] > 2 and counts["embedded"] == counts["n"] and sum(seen) == counts["n"]
    with db.connection() as conn:
        report = conn.execute("SELECT metadata FROM papers WHERE id = %s", (paper_id,)).fetchone()["metadata"]
    assert report["ingest"]["embedding"]["embedded"] == counts["n"]

    seen.clear()
    assert backfill.run() == 0 and seen == []  # nothing left to embed, nothing sent


def test_without_an_embedding_model_it_refuses(temp_db, monkeypatch):
    monkeypatch.setenv("EMBED_MODEL", "")
    with pytest.raises(RuntimeError, match="EMBED_MODEL"):
        backfill.run()
