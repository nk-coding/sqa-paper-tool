"""Timeouts, 429 and 5xx from the embedding endpoint are retried with backoff (Retry-After wins);
a service that stays down stops the run and leaves the chunks counted as without vector."""

from __future__ import annotations

import json

import httpx
import pytest

from sqa_papers import llm_priority
from sqa_papers.ingest import embed


def _vectors(request: httpx.Request) -> httpx.Response:
    inputs = json.loads(request.content)["input"]
    data = [{"index": i, "embedding": [1.0, 2.0]} for i in range(len(inputs))]
    return httpx.Response(200, json={"data": data})


@pytest.fixture
def sleeps(monkeypatch):
    slept: list[float] = []
    monkeypatch.setenv("EMBED_MODEL", "test-embed")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.invalid")
    monkeypatch.setattr(embed, "_sleep", slept.append)
    monkeypatch.setattr(llm_priority, "yield_to_turns", lambda **_kw: 0.0)
    return slept


def test_a_transient_error_is_retried_and_then_succeeds(sleeps):
    answers = iter([
        httpx.Response(503),
        httpx.Response(429, headers={"Retry-After": "7"}),
        "timeout",
    ])

    def handler(request):
        nxt = next(answers, None)
        if nxt == "timeout":
            raise httpx.ReadTimeout("slow", request=request)
        return nxt or _vectors(request)

    outcome = embed.embed_texts(["one", "two", "three"], transport=httpx.MockTransport(handler))
    assert outcome.summary() == {"embedded": 3, "total": 3, "failed": [], "retries": 3}
    assert sleeps == [1.0, 7.0, 4.0]  # backoff 1 s, then Retry-After, then backoff 4 s


def test_a_service_that_stays_down_stops_the_run_after_bounded_retries(sleeps):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(502)

    outcome = embed.embed_texts([f"t{i}" for i in range(40)], transport=httpx.MockTransport(handler))
    assert len(calls) == embed.RETRIES + 1
    assert outcome.summary()["embedded"] == 0 and outcome.summary()["total"] == 40
    assert outcome.stopped == "HTTP 502"
