"""Guard: short background calls (checker, classifier, figure descriptions) switch thinking off in a way
both Qwen 3.x (``enable_thinking``) and Qwen 4 (``reasoning_effort``; it refuses ``enable_thinking=false``
next to its default effort) accept, and a llm-proxy 502/503/504 ("no upstream inference server is
reachable") or a dropped connection is retried a few times instead of failing the call at once."""

import httpx
import pytest

from sqa_papers import llm


def test_the_no_thinking_body_speaks_both_template_dialects():
    kwargs = llm.NO_THINKING_BODY["chat_template_kwargs"]
    assert kwargs == {"enable_thinking": False, "reasoning_effort": "off"}


def _scripted(monkeypatch, answers: list):
    calls: list[str] = []

    def post(url, **_kwargs):
        calls.append(url)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer, request=httpx.Request("POST", url))

    monkeypatch.setattr(llm.httpx, "post", post)
    monkeypatch.setattr(llm, "_sleep", lambda _s: None)
    return calls


def test_gateway_hiccups_are_retried_until_an_answer_comes(monkeypatch):
    calls = _scripted(monkeypatch, [502, httpx.ConnectError("down"), 503, 200])
    assert llm.post_with_retries("http://proxy/v1/chat/completions").status_code == 200
    assert len(calls) == 4


def test_a_lasting_outage_returns_the_last_answer_and_other_errors_are_not_retried(monkeypatch):
    calls = _scripted(monkeypatch, [502, 502, 502, 502])
    assert llm.post_with_retries("http://proxy/v1/x").status_code == 502 and len(calls) == 4
    calls = _scripted(monkeypatch, [400])
    assert llm.post_with_retries("http://proxy/v1/x").status_code == 400 and len(calls) == 1


def test_a_connection_that_never_comes_raises_after_the_retries(monkeypatch):
    _scripted(monkeypatch, [httpx.ConnectError("down")] * 4)
    with pytest.raises(httpx.ConnectError):
        llm.post_with_retries("http://proxy/v1/x")
