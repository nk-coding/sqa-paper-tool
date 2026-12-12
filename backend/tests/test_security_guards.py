"""Pure guards for the security review fixes (no database needed)."""

from __future__ import annotations

from sqa_papers import config
from sqa_papers.access import budget, verify
from sqa_papers.auth.ratelimit import SlidingWindow


def _evidence(*quotes: str) -> list[dict]:
    return [{"key": f"s:{i}", "quote": q, "page": 1, "link": "x"} for i, q in enumerate(quotes)]


def test_evidence_quotes_beyond_the_budget_are_withheld_but_keep_their_address():
    kept, chars = budget.trim_quotes(_evidence("a" * 30, "b" * 30), remaining=40, max_chars=1000)
    assert chars == 30
    assert kept[0]["quote"] == "a" * 30
    assert kept[1]["quote"] is None and kept[1]["quote_withheld"] is True
    assert kept[1]["key"] == "s:1" and kept[1]["link"] == "x"


def test_an_exhausted_budget_withholds_every_quote():
    kept, chars = budget.trim_quotes(_evidence("abc"), remaining=0, max_chars=1000)
    assert chars == 0 and kept[0]["quote"] is None


def test_internal_viewers_get_all_quotes_uncharged():
    kept, chars = budget.trim_quotes(_evidence("abc"), remaining=None, max_chars=1)
    assert chars == 0 and kept[0]["quote"] == "abc"


def test_a_verify_job_is_invisible_to_other_users(monkeypatch):
    row = {"kind": "verify_claim", "status": "done", "error": None,
           "payload": {"paper_id": "p1", "user_id": "alice"}, "result": {"label": "supported"}}
    monkeypatch.setattr(verify.jobs, "get", lambda job_id: row)
    assert verify.job_status(1, lambda pid: True, "bob")["status"] == "unknown"
    assert verify.job_status(1, lambda pid: True, None)["status"] == "unknown"
    mine = verify.job_status(1, lambda pid: True, "alice")
    assert mine["status"] == "done" and mine["label"] == "supported"


def test_a_verify_job_without_owner_is_invisible(monkeypatch):
    row = {"kind": "verify_claim", "status": "done", "error": None,
           "payload": {"paper_id": "p1"}, "result": {}}
    monkeypatch.setattr(verify.jobs, "get", lambda job_id: row)
    assert verify.job_status(1, lambda pid: True, "alice")["status"] == "unknown"


def test_sign_in_is_blocked_after_too_many_failures_and_recovers():
    now = [0.0]
    window = SlidingWindow(limit=3, window=60, clock=lambda: now[0])
    for _ in range(3):
        assert not window.blocked("ip:1", "user:a")
        window.hit("ip:1", "user:a")
    assert window.blocked("ip:1", "user:a")
    assert window.blocked("user:a")  # another IP is still blocked for that username
    now[0] = 61
    assert not window.blocked("ip:1", "user:a")


def test_cookies_are_secure_by_default_behind_https(monkeypatch):
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://papers.example.org")
    assert config.load_settings().cookie_secure is True
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://localhost:5173")
    assert config.load_settings().cookie_secure is False
    monkeypatch.setenv("COOKIE_SECURE", "true")
    assert config.load_settings().cookie_secure is True
