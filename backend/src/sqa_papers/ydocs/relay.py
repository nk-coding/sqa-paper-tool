"""Awareness across API processes: ``NOTIFY yawareness '<json>'``.

A browser's awareness update (cursor, selection, ``user`` name/colour) reaches the room of its own
process; ``rooms.RoomManager`` relays it to the rooms of the same file in other processes:

- Payload ``{"f": file_id, "o": origin, "u": base64(awareness update)}``; ``origin`` is the random
  id of the sending ``RoomManager`` (one per process and event loop), so a process skips its own
  notifications. ``{"f", "o", "q": 1}`` asks the other processes to send the states of their
  clients in that file (sent when a room is created there).
- Payloads over ``MAX_PAYLOAD`` bytes (Postgres allows < 8000) are dropped, not split.
- Per client at most one relayed update per ``INTERVAL`` seconds; changes in between are
  coalesced (the update is encoded when it is sent, so it carries the newest state and clock).
- Received states are tracked per room; states without a renewal for ``REMOTE_TIMEOUT`` seconds
  (browsers renew every 15 s; a crashed process never sends the removal) are removed.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import json
import logging
from dataclasses import dataclass, field

import psycopg

from ..config import settings

log = logging.getLogger(__name__)

CHANNEL = "yawareness"
MAX_PAYLOAD = 7900
INTERVAL = 0.1
REMOTE_TIMEOUT = 45.0


@dataclass
class Message:
    file_id: str
    origin: str
    update: bytes | None = None
    query: bool = False


def encode(message: Message) -> str | None:
    """The NOTIFY payload, or None when it would exceed ``MAX_PAYLOAD``."""
    body: dict = {"f": message.file_id, "o": message.origin}
    if message.query:
        body["q"] = 1
    else:
        body["u"] = base64.b64encode(message.update or b"").decode("ascii")
    payload = json.dumps(body, separators=(",", ":"))
    if len(payload) > MAX_PAYLOAD:
        log.info("awareness update for %s too large to relay (%d bytes); dropped", message.file_id,
                 len(payload))
        return None
    return payload


def decode(payload: str) -> Message | None:
    try:
        body = json.loads(payload)
        if not isinstance(body, dict) or not all(isinstance(body.get(k), str) for k in ("f", "o")):
            return None
        if body.get("q"):
            return Message(body["f"], body["o"], query=True)
        return Message(body["f"], body["o"], base64.b64decode(body["u"], validate=True))
    except (ValueError, KeyError, TypeError, binascii.Error):
        return None


@dataclass
class Throttle:
    """Per client: awareness ids waiting to be relayed and when the next relay may go out."""

    ids: set[int] = field(default_factory=set)
    next_at: float = 0.0
    task: asyncio.Task | None = None


class Publisher:
    """One autocommit connection per ``RoomManager`` for sending notifications (opened lazily)."""

    def __init__(self) -> None:
        self.conn: psycopg.AsyncConnection | None = None
        self.lock = asyncio.Lock()

    async def notify(self, payload: str) -> None:
        async with self.lock:
            for attempt in range(2):
                try:
                    if self.conn is None or self.conn.closed:
                        self.conn = await psycopg.AsyncConnection.connect(settings.database_url,
                                                                          autocommit=True)
                    await self.conn.execute("SELECT pg_notify(%s, %s)", (CHANNEL, payload))
                    return
                except psycopg.Error:
                    await self._drop()
                    if attempt:
                        log.warning("awareness relay failed; update dropped", exc_info=True)

    async def close(self) -> None:
        async with self.lock:
            await self._drop()

    async def _drop(self) -> None:
        conn, self.conn = self.conn, None
        if conn is not None:
            try:
                await conn.close()
            except Exception:  # noqa: BLE001 - already broken
                pass
