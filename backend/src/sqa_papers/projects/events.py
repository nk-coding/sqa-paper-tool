"""Project events: ``NOTIFY project_events '<json>'`` and the per-process hub behind the SSE route.

Payload: ``{"project_id", "type", "data"}``. Postgres delivers notifications on commit, so a
publish inside a rolled-back transaction is never seen. Payloads are limited to 8000 bytes;
larger ``data`` is replaced by ``{"truncated": true}`` (clients refetch anyway).
SSE frames: ``event: <type>\\ndata: <json of data>\\n\\n``; a comment every ``KEEPALIVE`` seconds.

- One ``LISTEN project_events`` connection per process (``Hub``, one per event loop) fans events
  out to in-memory subscriber queues; it starts with the first subscriber and stops with the
  last. A subscriber more than ``MAX_QUEUE`` events behind is dropped (its stream ends, the
  browser reconnects and refetches).
- Concurrent SSE streams are capped per viewer identity (``MAX_STREAMS_PER_VIEWER``) and per
  project (``MAX_STREAMS_PER_PROJECT``); ``subscribe`` raises ``TooManyStreams`` (→ 429).
- ``access`` events are internal: share-link revocations and member changes publish them, live
  connections (SSE streams, document websockets) re-resolve their viewer on them and every
  ``RECHECK_SECONDS``. They are never sent to browsers. After a listener reconnect every
  subscriber gets a synthetic ``access`` event (notifications may have been missed).
- ``presence`` events (``ydocs.presence``) carry who has which file open; while the hub listens it
  also deletes expired presence rows every ``PRESENCE_SWEEP`` seconds (an API process that died
  cannot remove its own), and SSE streams start with the current list.
"""

from __future__ import annotations

import asyncio
import json
import logging
import weakref
from collections import Counter
from collections.abc import AsyncIterator, Callable, Iterable

import psycopg

from ..config import settings

log = logging.getLogger(__name__)

CHANNEL = "project_events"
KEEPALIVE = 20.0
MAX_PAYLOAD = 7900
TYPES = ("files", "build", "comments", "claims", "suggestions", "refs", "git", "members", "project",
         "presence", "papers")
ACCESS = "access"  # internal: live connections re-resolve their viewer
RECHECK_SECONDS = 30.0
MAX_QUEUE = 500
MAX_STREAMS_PER_VIEWER = 8
MAX_STREAMS_PER_PROJECT = 200
READY_TIMEOUT = 15.0
PRESENCE_SWEEP = 15.0


def encode(project_id: str, type: str, data: dict) -> str:
    payload = json.dumps({"project_id": str(project_id), "type": type, "data": data or {}}, default=str)
    if len(payload.encode()) > MAX_PAYLOAD:
        payload = json.dumps({"project_id": str(project_id), "type": type, "data": {"truncated": True}})
    return payload


def publish(conn, project_id: str, type: str, data: dict) -> None:
    """Announce a change to every SSE subscriber of the project (delivered on commit)."""
    conn.execute("SELECT pg_notify(%s, %s)", (CHANNEL, encode(project_id, type, data)))


def sse_frame(event: dict) -> str:
    return f"event: {event['type']}\ndata: {json.dumps(event.get('data') or {}, default=str)}\n\n"


def publish_access(conn, project_id: str, **data: str) -> None:
    """Tell live connections of the project to re-check access (share link revoked, member changed)."""
    publish(conn, project_id, ACCESS, {k: str(v) for k, v in data.items()})


def _decode(payload: str) -> dict | None:
    try:
        event = json.loads(payload)
    except ValueError:
        return None
    if not isinstance(event, dict) or not isinstance(event.get("project_id"), str) or not event.get("type"):
        return None
    return event




class TooManyStreams(Exception):
    """Too many concurrent event streams for this viewer or project (HTTP 429)."""


class Dropped(Exception):
    """The subscriber fell more than ``MAX_QUEUE`` events behind and was dropped."""


_DROPPED = object()


class Subscription:
    """One consumer's queue of a project's events (optionally only some ``types``)."""

    def __init__(self, hub: Hub, project_id: str, identity: str | None, types: Iterable[str] | None) -> None:
        self.hub, self.project_id, self.identity = hub, project_id, identity
        self.types = frozenset(types) if types is not None else None
        self.queue: asyncio.Queue = asyncio.Queue()
        self.dropped = self.closed = False

    def put(self, event: dict) -> None:
        if self.dropped or (self.types is not None and event["type"] not in self.types):
            return
        if self.queue.qsize() >= MAX_QUEUE:
            log.warning("project event subscriber too slow; dropping it")
            self.dropped = True
            event = _DROPPED  # type: ignore[assignment]
        self.queue.put_nowait(event)

    async def get(self, timeout: float | None) -> dict | None:
        """The next event, or None after ``timeout`` seconds without one. Raises ``Dropped``."""
        try:
            event = await asyncio.wait_for(self.queue.get(), timeout)
        except TimeoutError:
            return None
        if event is _DROPPED:
            raise Dropped()
        return event

    def close(self) -> None:
        """Idempotent: leave the hub (also safe if the stream body never started)."""
        if not self.closed:
            self.closed = True
            self.hub.unsubscribe(self)


class Hub:
    """The project-event subscribers of one event loop and their shared ``LISTEN`` task."""

    def __init__(self) -> None:
        self.subscribers: dict[str, set[Subscription]] = {}
        self.per_identity: Counter[str] = Counter()
        self.per_project: Counter[str] = Counter()
        self.listening = asyncio.Event()
        self._listener: asyncio.Task | None = None

    def subscribe(self, project_id: str, identity: str | None = None,
                  types: Iterable[str] | None = None) -> Subscription:
        """A new subscription; ``identity`` (an SSE stream's viewer) counts against the caps."""
        project_id = str(project_id)
        if identity is not None:
            if self.per_identity[identity] >= MAX_STREAMS_PER_VIEWER:
                raise TooManyStreams("too many open event streams for this viewer")
            if self.per_project[project_id] >= MAX_STREAMS_PER_PROJECT:
                raise TooManyStreams("too many open event streams for this project")
            self.per_identity[identity] += 1
            self.per_project[project_id] += 1
        sub = Subscription(self, project_id, identity, types)
        self.subscribers.setdefault(project_id, set()).add(sub)
        if self._listener is None or self._listener.done():
            self.listening.clear()
            self._listener = asyncio.get_running_loop().create_task(self._listen())
        return sub

    def unsubscribe(self, sub: Subscription) -> None:
        subs = self.subscribers.get(sub.project_id, set())
        if sub not in subs:
            return
        subs.discard(sub)
        if not subs:
            del self.subscribers[sub.project_id]
        if sub.identity is not None:
            _decrement(self.per_identity, sub.identity)
            _decrement(self.per_project, sub.project_id)
        if not self.subscribers and self._listener is not None:
            self._listener.cancel()
            self._listener = None
            self.listening.clear()

    async def ready(self, timeout: float = READY_TIMEOUT) -> None:
        """Wait until LISTEN is active (raises ``TimeoutError`` when the database is unreachable)."""
        await asyncio.wait_for(self.listening.wait(), timeout)

    def deliver(self, event: dict) -> None:
        for sub in list(self.subscribers.get(event["project_id"], ())):
            sub.put(event)

    def _resync_all(self) -> None:
        for project_id in list(self.subscribers):
            self.deliver({"project_id": project_id, "type": ACCESS, "data": {"resync": True}})

    async def _listen(self) -> None:
        connected_before = False
        sweeper = asyncio.create_task(_sweep_presence())
        try:
            while True:
                try:
                    await self._listen_once(resync=connected_before)
                except asyncio.CancelledError:
                    raise
                except Exception:  # noqa: BLE001 - reconnect; subscribers re-check access afterwards
                    connected_before = connected_before or self.listening.is_set()
                    log.warning("LISTEN %s failed; reconnecting", CHANNEL, exc_info=True)
                    self.listening.clear()
                    await asyncio.sleep(1)
        finally:
            sweeper.cancel()

    async def _listen_once(self, resync: bool) -> None:
        async with await psycopg.AsyncConnection.connect(settings.database_url, autocommit=True) as conn:
            await conn.execute(f"LISTEN {CHANNEL}")
            if resync:
                self._resync_all()
            self.listening.set()
            async for note in conn.notifies():
                if (event := _decode(note.payload)) is not None:
                    self.deliver(event)


async def _sweep_presence() -> None:
    from ..ydocs import presence

    while True:
        await asyncio.sleep(PRESENCE_SWEEP)
        try:
            await asyncio.to_thread(presence.expire_now)
        except Exception:  # noqa: BLE001 - the next sweep retries
            log.warning("expiring presence rows failed", exc_info=True)


def _decrement(counter: Counter[str], key: str) -> None:
    counter[key] -= 1
    if counter[key] <= 0:
        del counter[key]


_hubs: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, Hub] = weakref.WeakKeyDictionary()


def hub() -> Hub:
    loop = asyncio.get_running_loop()
    found = _hubs.get(loop)
    if found is None:
        found = _hubs[loop] = Hub()
    return found


async def listen(project_id: str, keepalive: float = KEEPALIVE,
                 identity: str | None = None) -> AsyncIterator[dict | None]:
    """Events of one project (``access`` included); yields ``None`` after ``keepalive`` seconds of
    silence. The first ``None`` means subscribed (lets the caller flush headers)."""
    sub = hub().subscribe(str(project_id), identity)
    try:
        await hub().ready()
        yield None
        while True:
            yield await sub.get(keepalive)
    finally:
        sub.close()


Recheck = Callable[[], object]  # synchronous; returns a falsy value when access is gone


async def _frames(sub: Subscription, keepalive: float, recheck: Recheck | None,
                  recheck_every: float) -> AsyncIterator[str]:
    loop = asyncio.get_running_loop()
    next_ping = next_check = loop.time()
    next_ping += keepalive
    next_check += recheck_every if recheck else float("inf")
    while True:
        try:
            event = await sub.get(max(0.0, min(next_ping, next_check) - loop.time()))
        except Dropped:
            return
        now = loop.time()
        if recheck and (now >= next_check or (event and event["type"] == ACCESS)):
            if not await asyncio.to_thread(recheck):
                log.info("project event stream for %s ended: access revoked", sub.project_id)
                return
            next_check = loop.time() + recheck_every
        if event is not None and event["type"] != ACCESS:
            yield sse_frame(event)
            next_ping = now + keepalive
        elif now >= next_ping:
            yield ": keep-alive\n\n"
            next_ping = now + keepalive


async def sse_stream(project_id: str, keepalive: float = KEEPALIVE, *, sub: Subscription | None = None,
                     recheck: Recheck | None = None, recheck_every: float = RECHECK_SECONDS,
                     initial: Callable[[], list[dict]] | None = None) -> AsyncIterator[str]:
    """``text/event-stream`` body for ``GET /api/projects/{id}/events``.

    ``recheck`` re-resolves the viewer (in a thread) every ``recheck_every`` seconds and on
    ``access`` events; the stream ends when it returns a falsy value. The first frame is sent
    once the hub listens, so events published after it arrive. ``initial`` (synchronous, run in a
    thread) gives events sent right after it (the current presence list).
    """
    sub = sub or hub().subscribe(str(project_id))
    started = False
    try:
        await sub.hub.ready()  # headers go out once LISTEN is active: nothing after them is missed
        started = True
        yield "retry: 3000\n\n"
        for event in await asyncio.to_thread(initial) if initial else []:
            yield sse_frame(event)
        async for frame in _frames(sub, keepalive, recheck, recheck_every):
            yield frame
    except (psycopg.Error, TimeoutError) as exc:
        log.warning("project event stream for %s ended: %s", project_id, exc)
        error = json.dumps({"detail": "event stream unavailable"})
        yield ("" if started else "retry: 3000\n\n") + f"event: error\ndata: {error}\n\n"
    finally:
        sub.close()
