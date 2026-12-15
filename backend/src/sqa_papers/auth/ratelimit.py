"""In-memory sliding-window limiter for sign-in attempts (per client IP and per username).

The client IP is ``client_address``: the peer, or behind proxies listed in ``TRUSTED_PROXIES`` the
right-most ``X-Forwarded-For`` entry that is not one of them (default: no proxy is trusted).

One process keeps its own counters; that is enough to stop online password guessing against a
single backend. Several replicas each allow the limit, which is still bounded.
"""

from __future__ import annotations

import ipaddress
import threading
import time
from collections import deque

from starlette.requests import HTTPConnection

WINDOW_SECONDS = 15 * 60


class SlidingWindow:
    def __init__(self, limit: int, window: float = WINDOW_SECONDS, clock=time.monotonic):
        self.limit, self.window, self.clock = limit, window, clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        hits = self._hits.setdefault(key, deque())
        while hits and now - hits[0] > self.window:
            hits.popleft()
        return hits

    def blocked(self, *keys: str) -> bool:
        """True when any key already used up its attempts in the window."""
        with self._lock:
            now = self.clock()
            return any(len(self._recent(k, now)) >= self.limit for k in keys)

    def attempt(self, *keys: str) -> bool:
        """Check and count in one step: False (nothing counted) when any key is used up, else the
        attempt counts for every key. Concurrent attempts cannot all pass a check made before any of
        them was counted; a successful one gives its count back with ``forgive``."""
        with self._lock:
            now = self.clock()
            hits = [self._recent(k, now) for k in keys]
            if any(len(h) >= self.limit for h in hits):
                return False
            for h in hits:
                h.append(now)
            return True

    def forgive(self, *keys: str) -> None:
        """Take back one counted attempt per key (a sign-in that succeeded)."""
        with self._lock:
            for k in keys:
                hits = self._hits.get(k)
                if hits:
                    hits.pop()

    def hit(self, *keys: str) -> None:
        """Count a failed attempt for every key."""
        with self._lock:
            now = self.clock()
            for k in keys:
                self._recent(k, now).append(now)

    def reset(self, *keys: str) -> None:
        with self._lock:
            for k in keys:
                self._hits.pop(k, None)


def _ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value.strip().strip("[]"))
    except ValueError:
        return None


def _trusted(addr: str, proxies: tuple[str, ...]) -> bool:
    ip = _ip(addr)
    return ip is not None and any(ip in ipaddress.ip_network(p, strict=False) for p in proxies)


def client_address(conn: HTTPConnection, proxies: tuple[str, ...]) -> str:
    """The client's address: the peer unless it is a trusted proxy; then walk ``X-Forwarded-For`` from
    the right (each proxy appends the address it saw) past the trusted ones. Entries left of the first
    untrusted address are the client's own claims and never used."""
    peer = conn.client.host if conn.client else "unknown"
    if not proxies or not _trusted(peer, proxies):
        return peer
    chain = [a.strip() for h in conn.headers.getlist("x-forwarded-for") for a in h.split(",") if a.strip()]
    for addr in reversed(chain):
        if not _trusted(addr, proxies):
            return addr if _ip(addr) is not None else peer
    return chain[0] if chain else peer
