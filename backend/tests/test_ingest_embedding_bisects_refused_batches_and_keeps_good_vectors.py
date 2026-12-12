"""A batch the embedding endpoint refuses is halved until the bad inputs are isolated; those get one
cleaned retry; every vector that worked is kept and the rest is counted. No network."""

from __future__ import annotations

import json

import httpx
import pytest

from sqa_papers import llm_priority
from sqa_papers.ingest import embed


class FakeEndpoint:
    """Refuses (400) any batch containing a marked text; returns NaN for another marker."""

    def __init__(self, refuse=("POISON", "\x00"), nan=("NANTEXT",), status=400):
        self.refuse, self.nan, self.status = refuse, nan, status
        self.batches: list[list[str]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        inputs = json.loads(request.content)["input"]
        self.batches.append(inputs)
        if any(m in t for t in inputs for m in self.refuse):
            return httpx.Response(self.status, json={"error": "invalid input"})
        data = [{"index": i, "embedding": [float("nan")] * 3 if any(m in t for m in self.nan)
                 else [float(len(t)), 1.0, 0.5]} for i, t in enumerate(inputs)]
        return httpx.Response(200, content=json.dumps({"data": data}))


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setenv("EMBED_MODEL", "test-embed")
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.invalid")
    monkeypatch.setattr(embed, "BATCH", 8)
    monkeypatch.setattr(embed, "_sleep", lambda _s: None)
    monkeypatch.setattr(llm_priority, "yield_to_turns", lambda **_kw: 0.0)


def test_a_refused_batch_is_bisected_and_the_good_vectors_are_kept():
    texts = [f"good passage {i}" for i in range(12)]
    texts[3] = "a POISON passage nobody can embed"
    texts[9] = "a passage with a NUL\x00 character"  # cleanable
    endpoint = FakeEndpoint()
    outcome = embed.embed_texts(texts, transport=httpx.MockTransport(endpoint))

    assert outcome.failed == [3]
    assert all(outcome.vectors[i] for i in range(12) if i != 3)
    assert outcome.summary() == {"embedded": 11, "total": 12, "failed": [3]}
    assert ["a passage with a NUL character"] in endpoint.batches  # the cleaned retry
    assert len(endpoint.batches) < 20  # halving, not one request per input


def test_a_non_finite_vector_counts_as_refused_and_is_never_kept():
    texts = ["fine", "NANTEXT​here", "NANTEXT"]
    outcome = embed.embed_texts(texts, transport=httpx.MockTransport(FakeEndpoint()))
    assert outcome.failed == [1, 2]  # the cleaned text still carries the marker


def test_an_auth_error_stops_the_run_without_bisecting():
    endpoint = FakeEndpoint(refuse=("good",), status=401)
    outcome = embed.embed_texts([f"good {i}" for i in range(20)], transport=httpx.MockTransport(endpoint))
    assert len(endpoint.batches) == 1
    assert outcome.summary()["embedded"] == 0 and outcome.stopped == "HTTP 401"


def test_cleaning_strips_controls_collapses_whitespace_and_truncates(monkeypatch):
    monkeypatch.setenv("EMBED_MAX_CHARS", "12")
    assert embed.clean("a\x00b​  c\n\td ﬁne text") == "a b c d fine"
