"""Which model each llm-proxy request goes to, and how often consecutive requests switch models.

A GPU server that cannot keep the chat, embedding and rerank models resident at once swaps (or
re-warms) a model whenever consecutive requests name different models, so the switch count is the
load figure that matters (docs/develop/llm-calls.md). Every call site that reaches the llm-proxy
calls :func:`record` right before its request:

* the process keeps totals (:func:`stats`) and logs each switch at DEBUG
  (``sqa_papers.llm_trace``), so ``LLM_TRACE=1`` (cli logging) shows the switches as they happen;
* :func:`tally` counts the calls of one unit of work (a chat turn, a background job) through a
  context variable, so threads started with ``contextvars.copy_context()`` (subagents) count too;
* :func:`listen` hands every call to a callback (tests record real sequences with it).

The switch count is per process: the API and the worker each see their own requests, the server
sees both interleaved, so its real count can only be higher.
"""

from __future__ import annotations

import contextvars
import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


@dataclass
class Tally:
    calls: int = 0
    switches: int = 0
    last: str | None = None
    models: dict[str, int] = field(default_factory=dict)

    def add(self, model: str) -> bool:
        """Count one call; True when it names another model than the call before."""
        switched = self.last is not None and self.last != model
        self.calls += 1
        self.switches += int(switched)
        self.models[model] = self.models.get(model, 0) + 1
        self.last = model
        return switched

    def summary(self) -> str:
        per_model = ", ".join(f"{m}×{n}" for m, n in sorted(self.models.items()))
        return f"{self.calls} model calls, {self.switches} model switches ({per_model or '-'})"


_LOCK = threading.Lock()
_PROCESS = Tally()
_LISTENERS: list[Callable[[str, str, int], None]] = []
_CURRENT: contextvars.ContextVar[Tally | None] = contextvars.ContextVar("llm_trace_tally", default=None)


def record(role: str, model: str | None, inputs: int = 1) -> None:
    """Note one request of ``role`` (``chat``, ``embed``, ``rerank``, ``vision``) to ``model``."""
    name = model or "?"
    with _LOCK:
        switched, last = _PROCESS.last not in (None, name), _PROCESS.last
        _PROCESS.add(name)
        listeners = list(_LISTENERS)
        total = _PROCESS.switches
        local = _CURRENT.get()
        if local is not None:
            local.add(name)
    if switched:
        log.debug("model switch %s -> %s (%s, %d inputs; %d switches in this process)",
                  last, name, role, inputs, total)
    for fn in listeners:
        fn(role, name, inputs)


def stats() -> dict:
    """Totals of this process: ``{calls, switches, models: {name: calls}}``."""
    with _LOCK:
        return {"calls": _PROCESS.calls, "switches": _PROCESS.switches, "models": dict(_PROCESS.models)}


@contextmanager
def tally() -> Iterator[Tally]:
    """Count the model calls made inside the block (this context and copies of it)."""
    counter = Tally()
    token = _CURRENT.set(counter)
    try:
        yield counter
    finally:
        _CURRENT.reset(token)


@contextmanager
def listen() -> Iterator[list[tuple[str, str, int]]]:
    """Collect ``(role, model, inputs)`` of every call any thread makes inside the block."""
    seen: list[tuple[str, str, int]] = []

    def collect(role: str, model: str, inputs: int) -> None:
        seen.append((role, model, inputs))

    with _LOCK:
        _LISTENERS.append(collect)
    try:
        yield seen
    finally:
        with _LOCK:
            _LISTENERS.remove(collect)


def switches(models: list[str]) -> int:
    """Switches in a sequence of model names (consecutive pairs that differ)."""
    return sum(1 for a, b in zip(models, models[1:], strict=False) if a != b)
