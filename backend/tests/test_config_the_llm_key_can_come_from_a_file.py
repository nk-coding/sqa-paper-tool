"""Guard: the llm-proxy key can be given as a file (``LLM_API_KEY_FILE``: a mounted Secret, a key file
on disk) so it never has to be copied into ``.env``. The file wins over ``LLM_API_KEY``, its
surrounding whitespace is dropped, the chat client and the ingest calls (embeddings, figure
descriptions) both send it, and an unreadable file fails loudly instead of running without a key."""

import pytest

from sqa_papers import config
from sqa_papers.ingest import _cfg


def _load(monkeypatch, **env):
    for name in ("LLM_API_KEY", "LLM_API_KEY_FILE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    loaded = config.load_settings()
    monkeypatch.setattr(config, "settings", loaded)  # what _cfg reads; monkeypatch restores it
    return loaded


def test_the_key_file_wins_and_reaches_chat_and_ingest_calls(monkeypatch, tmp_path):
    key = tmp_path / "gateway-key"
    key.write_text("  sk-from-file\n", encoding="utf-8")
    assert _load(monkeypatch, LLM_API_KEY="sk-stale", LLM_API_KEY_FILE=str(key)).llm_api_key == "sk-from-file"
    assert _cfg.llm_headers() == {"Authorization": "Bearer sk-from-file"}


def test_an_empty_key_in_the_environment_defers_to_the_file(monkeypatch, tmp_path):
    key = tmp_path / "key"
    key.write_text("sk-file", encoding="utf-8")
    _load(monkeypatch, LLM_API_KEY="", LLM_API_KEY_FILE=str(key))
    assert _cfg.llm_headers() == {"Authorization": "Bearer sk-file"}


def test_without_a_file_the_plain_variable_is_used(monkeypatch):
    assert _load(monkeypatch, LLM_API_KEY="sk-plain").llm_api_key == "sk-plain"


def test_an_unreadable_key_file_fails_loudly(monkeypatch, tmp_path):
    with pytest.raises(RuntimeError, match="LLM_API_KEY_FILE"):
        _load(monkeypatch, LLM_API_KEY_FILE=str(tmp_path / "missing"))
