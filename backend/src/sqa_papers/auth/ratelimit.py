"""In-memory sliding-window limiter for sign-in attempts (per client IP and per username).

One process keeps its own counters; that is enough to stop online password guessing against a
single backend. Several replicas each allow the limit, which is still bounded.
"""

from __future__ import annotations

import threading
import time
from collections import deque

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
