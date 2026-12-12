"""y-websocket wire messages (y-protocols sync + awareness), as the browser's provider speaks them."""

from __future__ import annotations

from dataclasses import dataclass

from . import lib0

MSG_SYNC = 0
MSG_AWARENESS = 1
MSG_AUTH = 2
MSG_QUERY_AWARENESS = 3

SYNC_STEP1 = 0  # payload: state vector
SYNC_STEP2 = 1  # payload: update (answer to step 1)
SYNC_UPDATE = 2  # payload: update


@dataclass(frozen=True)
class Message:
    kind: int
    sub: int | None
    payload: bytes


def parse(data: bytes) -> Message | None:
    try:
        r = lib0.Reader(data)
        kind = r.var_uint()
        if kind == MSG_SYNC:
            sub = r.var_uint()
            return Message(kind, sub, r.var_bytes())
        if kind == MSG_AWARENESS:
            return Message(kind, None, r.var_bytes())
        return Message(kind, None, b"")
    except IndexError:
        return None


def sync_step1(state_vector: bytes) -> bytes:
    return lib0.var_uint(MSG_SYNC) + lib0.var_uint(SYNC_STEP1) + lib0.var_bytes(state_vector)


def sync_step2(update: bytes) -> bytes:
    return lib0.var_uint(MSG_SYNC) + lib0.var_uint(SYNC_STEP2) + lib0.var_bytes(update)


def sync_update(update: bytes) -> bytes:
    return lib0.var_uint(MSG_SYNC) + lib0.var_uint(SYNC_UPDATE) + lib0.var_bytes(update)


def awareness(update: bytes) -> bytes:
    return lib0.var_uint(MSG_AWARENESS) + lib0.var_bytes(update)
