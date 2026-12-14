"""Ingest embeds a paper's passages in batches of ``embed.BATCH`` (one request per batch, all to the
embedding model back to back), never one request per passage, and every request is recorded by
``llm_trace``. No network."""

from __future__ import annotations

import json

import httpx

from sqa_papers import llm_priority, llm_trace
from sqa_papers.ingest import embed


def _endpoint(request: httpx.Request) -> httpx.Response:
    inputs = json.loads(request.content)["input"]
    data = [{"index": i, "embedding": [1.0, 0.5]} for i in range(len(inputs))]
    return httpx.Response(200, content=json.dumps({"data": data}))


def test_a_paper_with_seventy_passages_takes_three_embedding_requests(monkeypatch):
    monkeypatch.setenv("EMBED_MODEL", "test-embed")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.invalid")
    monkeypatch.setattr(llm_priority, "yield_to_turns", lambda **_kw: 0.0)
    with llm_trace.listen() as seen:
        outcome = embed.embed_texts([f"passage {i}" for i in range(70)],
                                    transport=httpx.MockTransport(_endpoint))
    assert outcome.summary()["embedded"] == 70
    assert seen == [("embed", "test-embed", 32), ("embed", "test-embed", 32), ("embed", "test-embed", 6)]
