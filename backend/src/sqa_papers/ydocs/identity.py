"""Awareness identity is the server's (ADR 3 §9; docs/develop/live-editing.md#presence).

A y-websocket peer announces its cursor with an awareness state ``{"user": {"name", "color"}, …}``
under a Yjs client id. The browser chooses both, so a peer could show itself under a member's name, or
overwrite another peer's cursor by sending its client id. The room therefore runs every awareness
message of a socket through :func:`stamp`:

- a socket owns exactly one client id, the first it announces that no other peer holds; entries for
  any other id are dropped;
- the state's ``user.name`` and ``user.color`` are replaced by the socket's: the name the server
  resolved for the viewer (guests marked "(guest)", agent tokens "(agent)") and a colour derived from
  who it is.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass

from . import lib0

PALETTE = ("#30bced", "#6eeb83", "#ffbc42", "#ee6352", "#9ac2c9", "#8acb88", "#1be7ff", "#c792ea",
           "#f78c6c", "#82aaff")
MAX_ENTRIES = 64


def colour_for(seed: str) -> str:
    return PALETTE[int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16) % len(PALETTE)]


def label(viewer) -> str:
    """The name a viewer's cursor and presence show: share-link visitors "Name (guest)", agent tokens
    "Name (agent)", members their display name."""
    name = viewer.display_name
    if getattr(viewer, "share_link_id", None):
        return f"{name} (guest)"
    if getattr(viewer, "token_id", None):
        return f"{name} (agent)"
    return name


@dataclass
class Stamp:
    """The identity of one socket and the awareness client id it owns (bound on first use)."""

    name: str
    color: str
    client_id: int | None = None


def _entries(update: bytes) -> list[tuple[int, int, str]]:
    reader = lib0.Reader(update)
    count = reader.var_uint()
    if count > MAX_ENTRIES:
        raise ValueError("too many awareness entries")
    return [(reader.var_uint(), reader.var_uint(), reader.var_string()) for _ in range(count)]


def _stamped(state_json: str, stamp: Stamp) -> str:
    state = json.loads(state_json)
    if not isinstance(state, dict):
        return "null" if state is None else json.dumps({"user": {"name": stamp.name, "color": stamp.color}})
    user = state.get("user") if isinstance(state.get("user"), dict) else {}
    state["user"] = {**user, "name": stamp.name, "color": stamp.color}
    return json.dumps(state, separators=(",", ":"))


def stamp(update: bytes, own: Stamp, taken: Callable[[int], bool]) -> bytes | None:
    """The awareness update with only the socket's own entry, stamped; None when nothing is left.
    ``taken(id)``: another peer holds that client id. Raises ``ValueError`` on garbage."""
    kept = []
    for client_id, clock, state_json in _entries(update):
        if own.client_id is None and not taken(client_id):
            own.client_id = client_id
        if client_id != own.client_id:
            continue
        state = lib0.var_string(_stamped(state_json, own))
        kept.append(lib0.var_uint(client_id) + lib0.var_uint(clock) + state)
    return lib0.var_uint(len(kept)) + b"".join(kept) if kept else None
