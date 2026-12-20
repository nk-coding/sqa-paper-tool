"""Guard: `EMBED_BASE_URL` addresses the embedding model separately from the chat model.

A gateway that routes by model name needs one address for both, and that stays the default. A server
that serves one model family per path -- a GPU orchestrator with `/proxy/<service>/v1` -- does not:
its chat model and its embedding model are two different URLs, and without this the embedding call
goes to the chat service and 404s (docs/develop/deployment.md, "Models")."""

import pytest

from sqa_papers import config

BASE = {"LLM_BASE_URL": "http://orchestrator:8080/proxy/qwen4-server/v1", "EMBED_MODEL": "e"}


@pytest.fixture
def env(monkeypatch):
    def apply(**values):
        for name in ("LLM_BASE_URL", "EMBED_BASE_URL", "EMBED_MODEL"):
            monkeypatch.delenv(name, raising=False)
        for key, value in values.items():
            monkeypatch.setenv(key, value)
        return config.load_settings()

    return apply


def test_embeddings_follow_the_chat_endpoint_when_nothing_else_is_said(env):
    s = env(**BASE)
    assert s.embed_base_url == s.llm_base_url == "http://orchestrator:8080/proxy/qwen4-server/v1"


def test_embeddings_take_their_own_endpoint_when_one_is_set(env):
    s = env(**BASE, EMBED_BASE_URL="http://orchestrator:8080/proxy/ollama/v1")
    assert s.llm_base_url == "http://orchestrator:8080/proxy/qwen4-server/v1"
    assert s.embed_base_url == "http://orchestrator:8080/proxy/ollama/v1"


def test_a_v1_suffix_is_added_to_the_embedding_endpoint_as_well(env):
    s = env(**BASE, EMBED_BASE_URL="http://orchestrator:8080/proxy/ollama")
    assert s.embed_base_url.endswith("/v1")


def test_the_embedding_request_goes_to_the_embedding_endpoint(monkeypatch):
    """Settings is a frozen dataclass, so the whole object is replaced rather than its fields set."""
    import dataclasses

    from sqa_papers import llm

    seen: dict = {}

    class Resp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"index": 0, "embedding": [0.0, 1.0]}]}

    def fake_post(url, **kwargs):
        seen["url"] = url
        return Resp()

    monkeypatch.setattr(llm, "settings", dataclasses.replace(
        llm.settings, llm_provider="openai", embed_model="e",
        llm_base_url="http://chat/v1", embed_base_url="http://vectors/v1"))
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    assert llm.embed(["hello"]) == [[0.0, 1.0]]
    assert seen["url"] == "http://vectors/v1/embeddings"
