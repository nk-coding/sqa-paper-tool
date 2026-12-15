"""Guard (ADR 3 §12 "Chat", review M5c/d): a chat turn names only a model the deployment offers
(``LLM_MODEL`` and ``LLM_CHAT_MODELS``; else 422 ``model_not_allowed``), and each user has a number of
turns per hour and of turns running at once, counted in the database so every backend process shares
them (429 ``chat_turn_limit``)."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, override, signed_in, temp_db  # noqa: F401
from reorg_agents_support import project_of

from sqa_papers.access.common import AccessError
from sqa_papers.chat import limits
from sqa_papers.config import settings


def test_only_configured_models_are_allowed():
    with override(chat_models=("big-model",)):
        assert limits.model_allowed(None) and limits.model_allowed(settings.llm_model)
        assert limits.model_allowed("big-model")
        assert not limits.model_allowed("gpt-from-the-request") and not limits.model_allowed("big")


def test_running_turns_are_limited_and_a_finished_one_frees_its_slot(temp_db):
    with override(chat_concurrent_turns=2, chat_turns_per_hour=100):
        a, b = limits.admit_turn("u-1"), limits.admit_turn("u-1")
        with pytest.raises(AccessError) as refused:
            limits.admit_turn("u-1")
        assert refused.value.code == "chat_turn_limit" and refused.value.status == 429
        limits.admit_turn("u-2")  # another user has their own slots
        limits.release_turn(a)
        limits.release_turn(limits.admit_turn("u-1"))
        limits.release_turn(b)


def test_turns_per_hour_are_limited_and_a_refusal_is_not_counted(temp_db):
    with override(chat_concurrent_turns=100, chat_turns_per_hour=3):
        for _ in range(3):
            limits.release_turn(limits.admit_turn("u-3"))
        for _ in range(2):
            with pytest.raises(AccessError):
                limits.admit_turn("u-3")
    with override(chat_concurrent_turns=100, chat_turns_per_hour=4):
        limits.admit_turn("u-3")  # the two refusals left no events behind


def test_the_messages_route_refuses_other_models_and_turns_beyond_the_limit(app):
    owner, _ = signed_in(app)
    pid = project_of(owner, "Chat limits")
    chat = owner.post(f"/api/projects/{pid}/chats", json={}).json()
    url = f"/api/projects/{pid}/chats/{chat['id']}/messages"
    wrong = owner.post(url, json={"message": "hi", "model": "some-other-model"})
    assert wrong.status_code == 422 and wrong.json()["code"] == "model_not_allowed"
    with override(chat_turns_per_hour=0):
        limited = owner.post(url, json={"message": "hi"})
    assert limited.status_code == 429 and limited.json()["code"] == "chat_turn_limit"
