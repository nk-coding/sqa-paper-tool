"""Guard: the sign-in limiter checks and counts in one step (concurrent guesses cannot all slip through
a check made before any was counted), and it takes the client address from ``X-Forwarded-For`` only
behind proxies listed in ``TRUSTED_PROXIES`` (default: none)."""

import threading
from types import SimpleNamespace

import pytest
from starlette.datastructures import Headers

from sqa_papers import config
from sqa_papers.auth.ratelimit import SlidingWindow, client_address


def _conn(peer: str, *forwarded: str):
    headers = Headers(raw=[(b"x-forwarded-for", f.encode()) for f in forwarded])
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers=headers)


def test_concurrent_attempts_never_exceed_the_limit():
    window = SlidingWindow(limit=5, window=60)
    passed, start = [], threading.Barrier(40)

    def guess() -> None:
        start.wait()
        if window.attempt("ip:1", "user:a"):
            passed.append(1)

    threads = [threading.Thread(target=guess) for _ in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(passed) == 5


def test_a_successful_attempt_gives_its_count_back():
    now = [0.0]
    window = SlidingWindow(limit=2, window=60, clock=lambda: now[0])
    for _ in range(5):
        assert window.attempt("ip:1")
        window.forgive("ip:1")
    assert window.attempt("ip:1") and window.attempt("ip:1")
    assert not window.attempt("ip:1")
    now[0] = 61
    assert window.attempt("ip:1")


def test_without_trusted_proxies_the_forwarded_header_is_ignored():
    assert client_address(_conn("10.0.0.5", "203.0.113.7"), ()) == "10.0.0.5"


def test_behind_trusted_proxies_the_right_most_untrusted_address_is_the_client():
    proxies = ("127.0.0.1/32", "10.42.0.0/16")
    # the client claims 1.2.3.4 itself; the ingress saw 203.0.113.7; the pod nginx saw the ingress
    assert client_address(_conn("127.0.0.1", "1.2.3.4, 203.0.113.7", "10.42.3.9"), proxies) == "203.0.113.7"
    assert client_address(_conn("127.0.0.1"), proxies) == "127.0.0.1"
    assert client_address(_conn("198.51.100.2", "1.2.3.4"), proxies) == "198.51.100.2"  # peer not trusted


def test_trusted_proxies_are_parsed_from_the_setting(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXIES", "127.0.0.1, 10.42.0.0/16 ::1")
    assert config.load_settings().trusted_proxies == ("127.0.0.1/32", "10.42.0.0/16", "::1/128")
    monkeypatch.delenv("TRUSTED_PROXIES")
    assert config.load_settings().trusted_proxies == ()
    monkeypatch.setenv("TRUSTED_PROXIES", "proxy.local")
    with pytest.raises(RuntimeError, match="TRUSTED_PROXIES"):
        config.load_settings()
