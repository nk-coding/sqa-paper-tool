"""Live rooms: one in-memory Y.Doc per open text file per process, served over y-websocket.

- A room loads snapshot + updates from Postgres, answers sync step 1/2, applies updates of
  clients that may write, broadcasts every document change and awareness to its clients.
- Each client update is persisted (``store.append``, with the client's ``Actor``) before the
  client's next message is handled. If persisting fails, the room closes all its clients;
  their providers reconnect and resend what the server lacks.
- One ``LISTEN ydoc`` connection per process feeds updates written elsewhere (other API
  processes, the worker, ``ydocs.service``) into the open rooms. Ids the room wrote itself are
  skipped; applying an update twice is a no-op anyway (and then nothing is broadcast). A
  missing row (compacted meanwhile) or a listener reconnect reloads the full state.
- Clients that may not write (viewers, commenters, generated files) still sync and share
  awareness; their document updates are dropped. ``client.can_write`` may change while the
  socket is open (the websocket route re-checks access, see ``api/routes/ydoc_ws.py``).
- A message the room cannot decode (garbage state vector, update or awareness) closes only the
  sending socket with ``CLOSE_BAD_MESSAGE``; the room and its other clients carry on. Messages
  over ``MAX_MESSAGE_BYTES`` close the socket with ``CLOSE_TOO_LARGE``; each socket's messages
  are throttled by a token bucket (``MESSAGE_RATE``/s, burst ``MESSAGE_BURST``, a message costs
  1 + its size in 64 KiB blocks): over the rate, the server simply reads that socket slower.
- A room without clients is unloaded after ``IDLE_SECONDS``; the listener stops with the
  last room.
- Awareness (cursors, names) crosses processes through ``NOTIFY yawareness`` (``relay``): a
  client's awareness changes are relayed (throttled per client), the same ``LISTEN`` connection
  applies other processes' updates to the open room, and a new room asks the others for their
  clients' states. Each socket also has a ``presence.Presence`` row (project-level presence).

Rooms belong to an event loop (``RoomManager`` per running loop).
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
import weakref
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

import psycopg
from pycrdt import Awareness

from .. import db
from ..builds import auto
from ..config import settings
from . import identity, presence, protocol, relay, store
from .model import Actor
from .text import EMPTY_UPDATE, load_doc

log = logging.getLogger(__name__)

IDLE_SECONDS = 30.0
MAX_QUEUE = 2000
_OWN_IDS_KEEP = 1000
MAX_MESSAGE_BYTES = 2 * 1024 * 1024
MESSAGE_RATE = 50.0
MESSAGE_BURST = 200.0
_COST_BLOCK = 64 * 1024
CLOSE_BAD_MESSAGE = 4400
CLOSE_TOO_LARGE = 4413


class BadMessage(Exception):
    """A client message that cannot be decoded; only its sender is disconnected."""


class Socket(Protocol):
    async def send_bytes(self, data: bytes) -> None: ...
    async def close(self, code: int = 1000) -> None: ...


class Client:
    """One connection: outgoing messages go through a queue drained by its own task."""

    def __init__(self, ws: Socket, actor: Actor, can_write: bool,
                 entry: presence.Presence | None = None) -> None:
        self.ws, self.actor, self.can_write = ws, actor, can_write
        self.presence = entry
        self.awareness_ids: set[int] = set()
        seed = str(actor.user_id or actor.token_id or actor.share_link_id or id(self))
        self.stamp = identity.Stamp(entry.name if entry is not None else "?", identity.colour_for(seed))
        self.relay = relay.Throttle()
        self.queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self.closed = False
        self.close_code = 1000
        self.task = asyncio.create_task(self._pump())

    def kick(self, code: int) -> None:
        """Close this socket with ``code`` once the messages queued before are sent."""
        if not self.closed:
            self.close_code = code
            self.send(None)

    def send(self, message: bytes | None) -> None:
        if self.closed:
            return
        if self.queue.qsize() > MAX_QUEUE:
            log.warning("ydoc client too slow; dropping it")
            message = None
        self.closed = message is None
        self.queue.put_nowait(message)

    async def _pump(self) -> None:
        try:
            while (message := await self.queue.get()) is not None:
                await self.ws.send_bytes(message)
        except Exception:  # noqa: BLE001 - a broken socket ends only this client
            log.debug("ydoc client send failed", exc_info=True)
        await _close_quietly(self.ws, 1011 if message is not None else self.close_code)

    async def stop(self) -> None:
        self.send(None)
        try:
            await asyncio.wait_for(self.task, 5)
        except (TimeoutError, asyncio.CancelledError):
            self.task.cancel()


async def _close_quietly(ws: Socket, code: int) -> None:
    try:
        await ws.close(code=code)
    except Exception:  # noqa: BLE001 - already closed
        pass


REMOTE = "remote"  # origin of awareness updates relayed from other processes


class RoomHooks(Protocol):
    def relay_awareness(self, room: Room, client: Client, ids: list[int] | set[int]) -> None: ...
    def presence_changed(self, client: Client) -> None: ...


class Room:
    def __init__(self, file_id: str, hooks: RoomHooks | None = None) -> None:
        self.file_id = file_id
        self.hooks = hooks
        self.remote_seen: dict[int, float] = {}  # awareness ids from other processes → last seen
        self.doc, self.text = load_doc(None)
        self.clients: list[Client] = []
        self.ready = asyncio.Event()
        self.own_ids: dict[int, None] = {}
        self.unload_handle: asyncio.TimerHandle | None = None
        self._changes: list[bytes] = []
        self._edited = [0, 0]  # characters inserted, deleted by the update being applied
        self.awareness = Awareness(self.doc)
        self.awareness.set_local_state(None)  # the server itself is not a peer

    async def load(self) -> None:
        updates, _ = await asyncio.to_thread(_load_updates, self.file_id)
        for update in updates:
            self.doc.apply_update(update)
        self.doc.observe(lambda event: self._on_change(event.update))
        self.text.observe(self._on_edit)
        self.awareness.observe(self._on_awareness)
        self.ready.set()

    # -- broadcasting -------------------------------------------------------------------
    def _on_change(self, update: bytes) -> None:
        self._changes.append(update)
        self.broadcast(protocol.sync_update(update))

    def _on_edit(self, event: Any) -> None:
        for op in event.delta:
            self._edited[0] += len(op.get("insert") or "")
            self._edited[1] += op.get("delete") or 0

    def _drain(self) -> list[bytes]:
        changes, self._changes = self._changes, []
        return changes

    def broadcast(self, message: bytes) -> None:
        for client in list(self.clients):
            client.send(message)

    def _on_awareness(self, topic: str, payload: tuple[dict[str, Any], Any]) -> None:
        if topic != "update":
            return
        changes, origin = payload
        changed = changes["added"] + changes["updated"] + changes["removed"]
        if isinstance(origin, Client):
            origin.awareness_ids.update(changes["added"] + changes["updated"])
            origin.awareness_ids.difference_update(changes["removed"])
            self._local_awareness(origin, changed)
        elif origin == REMOTE:
            now = time.monotonic()
            self.remote_seen.update(dict.fromkeys(changes["added"] + changes["updated"], now))
            for removed in changes["removed"]:
                self.remote_seen.pop(removed, None)
        if changed:
            self.broadcast(protocol.awareness(self.awareness.encode_awareness_update(changed)))

    def _local_awareness(self, client: Client, ids: list[int]) -> None:
        """Relay a client's awareness change to other processes; follow its cursor colour."""
        if self.hooks is None or not ids:
            return
        self.hooks.relay_awareness(self, client, ids)
        entry = client.presence
        if entry is None:
            return
        colors = (presence.color_of(self.awareness.states.get(i)) for i in sorted(client.awareness_ids))
        color = next((c for c in colors if c), None)
        if color and color != entry.color:
            entry.color = color
            self.hooks.presence_changed(client)

    def apply_remote_awareness(self, update: bytes) -> None:
        """An awareness update relayed from another process (garbage is logged and ignored)."""
        try:
            self.awareness.apply_awareness_update(update, REMOTE)
        except Exception:  # noqa: BLE001 - a broken relay message must not harm the room
            log.info("ydoc room %s: undecodable relayed awareness ignored", self.file_id)

    def expire_remote(self, before: float) -> None:
        """Drop relayed states not renewed since ``before`` (their process may have died)."""
        stale = [i for i, seen in self.remote_seen.items() if seen < before]
        for i in stale:
            del self.remote_seen[i]
        if stale:
            self.awareness.remove_awareness_states(stale, "timeout")

    # -- clients --------------------------------------------------------------------------
    def add(self, client: Client) -> None:
        self.clients.append(client)
        client.send(protocol.sync_step1(self.doc.get_state()))
        if self.awareness.states:
            client.send(protocol.awareness(self.awareness.encode_awareness_update(list(self.awareness.states))))

    async def remove(self, client: Client) -> None:
        if client in self.clients:
            self.clients.remove(client)
        if client.awareness_ids:  # origin ``client``: the removal is relayed too
            self.awareness.remove_awareness_states(sorted(client.awareness_ids), client)
        await client.stop()

    async def handle(self, client: Client, data: bytes) -> None:
        """Answer one message. Raises ``BadMessage`` for undecodable input (the room is unharmed);
        any other exception means the room itself failed (e.g. persisting)."""
        message = protocol.parse(data)
        if message is None:
            raise BadMessage("truncated message")
        if message.kind == protocol.MSG_SYNC and message.sub == protocol.SYNC_STEP1:
            client.send(protocol.sync_step2(_decoding(self.doc.get_update, message.payload)))
        elif message.kind == protocol.MSG_SYNC and message.sub in (protocol.SYNC_STEP2, protocol.SYNC_UPDATE):
            await self._client_update(client, message.payload)
        elif message.kind == protocol.MSG_AWARENESS:
            # Only the socket's own client id, under the name and colour the server gave it (ADR 3 §9).
            update = _decoding(identity.stamp, message.payload, client.stamp,
                               lambda i: i in self.awareness.states and i not in client.awareness_ids)
            if update is not None:
                _decoding(self.awareness.apply_awareness_update, update, client)
        elif message.kind == protocol.MSG_QUERY_AWARENESS:
            ids = list(self.awareness.states)
            client.send(protocol.awareness(self.awareness.encode_awareness_update(ids)))

    async def _client_update(self, client: Client, update: bytes) -> None:
        if not client.can_write or update == EMPTY_UPDATE:
            return
        self._drain()
        self._edited = [0, 0]
        _decoding(self.doc.apply_update, update)  # all or nothing: a decode error changes nothing
        urgent = auto.is_big_edit(*self._edited)  # a paste or a cut block builds at once, typing waits
        for change in self._drain():  # only what was new to the room
            update_id = await asyncio.to_thread(_append, self.file_id, change, client.actor, urgent)
            self._remember(update_id)

    def _remember(self, update_id: int) -> None:
        self.own_ids[update_id] = None
        while len(self.own_ids) > _OWN_IDS_KEEP:
            self.own_ids.pop(next(iter(self.own_ids)))

    # -- updates from elsewhere -----------------------------------------------------------
    def apply_remote(self, update: bytes) -> None:
        self.doc.apply_update(update)
        self._drain()

    async def resync(self) -> None:
        updates, _ = await asyncio.to_thread(_load_updates, self.file_id)
        for update in updates:
            self.apply_remote(update)

    async def close_all(self, code: int = 1011) -> None:
        for client in list(self.clients):
            await self.remove(client)
            await _close_quietly(client.ws, code)


def _decoding(fn: Callable[..., Any], *args: Any) -> Any:
    """Run a decoding step of pycrdt; its errors (ValueError, RuntimeError, …) become ``BadMessage``."""
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 - pycrdt raises assorted types for garbage input
        raise BadMessage(str(exc)) from exc


class RateLimit:
    """Token bucket per socket; ``delay`` says how long to wait before handling the next message."""

    def __init__(self, rate: float | None = None, burst: float | None = None) -> None:
        self.rate = rate or MESSAGE_RATE
        self.burst = burst or MESSAGE_BURST
        self.tokens = self.burst
        self.stamp = time.monotonic()

    def delay(self, size: int) -> float:
        now = time.monotonic()
        self.tokens = min(self.burst, self.tokens + (now - self.stamp) * self.rate)
        self.stamp = now
        self.tokens -= 1 + size // _COST_BLOCK
        return max(0.0, -self.tokens / self.rate)


def _load_updates(file_id: str) -> tuple[list[bytes], int]:
    with db.connection() as conn:
        return store.load_updates(conn, file_id)


def _append(file_id: str, update: bytes, actor: Actor, urgent: bool = False) -> int:
    with db.connection() as conn:
        return store.append(conn, file_id, update, actor, urgent, live=True)


def _fetch(update_id: int) -> bytes | None:
    with db.connection() as conn:
        row = store.get_update(conn, update_id)
    return bytes(row["update"]) if row else None


def _compact(file_id: str) -> None:
    with db.connection() as conn:
        store.compact(conn, file_id)


class RoomManager:
    """The rooms of one event loop, their shared ``LISTEN ydoc, yawareness`` task, the awareness
    relay and the presence heartbeat."""

    def __init__(self) -> None:
        self.rooms: dict[str, Room] = {}
        self.listening = asyncio.Event()
        self.origin = uuid.uuid4().hex  # this manager in ``yawareness`` payloads
        self.publisher = relay.Publisher()
        self._listener: asyncio.Task | None = None
        self._maintainer: asyncio.Task | None = None
        self._background: set[asyncio.Task] = set()

    async def join(self, file_id: str) -> Room:
        await self._ensure_listener()
        room = self.rooms.get(file_id)
        if room is None:
            room = self.rooms[file_id] = Room(file_id, self)
            try:
                await room.load()
            except BaseException:
                self.rooms.pop(file_id, None)
                raise
            self._notify(relay.Message(file_id, self.origin, query=True))
        await room.ready.wait()
        if room.unload_handle is not None:
            room.unload_handle.cancel()
            room.unload_handle = None
        return room

    def release(self, room: Room) -> None:
        if room.clients or self.rooms.get(room.file_id) is not room:
            return
        loop = asyncio.get_running_loop()
        room.unload_handle = loop.call_later(IDLE_SECONDS, lambda: asyncio.ensure_future(self._unload(room)))

    async def _unload(self, room: Room) -> None:
        if room.clients or self.rooms.get(room.file_id) is not room:
            return
        del self.rooms[room.file_id]
        try:
            await asyncio.to_thread(_compact, room.file_id)
        except Exception:  # noqa: BLE001 - compaction is an optimisation
            log.warning("ydoc compaction of %s failed", room.file_id, exc_info=True)
        if not self.rooms and self._listener is not None:
            for task in (self._listener, self._maintainer):
                if task is not None:
                    task.cancel()
            self._listener = self._maintainer = None
            self.listening.clear()
            await self.publisher.close()

    # -- awareness relay and presence (RoomHooks) ----------------------------------------------
    def _spawn(self, coro) -> None:
        task = asyncio.ensure_future(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    def _notify(self, message: relay.Message) -> None:
        if (payload := relay.encode(message)) is not None:
            self._spawn(self.publisher.notify(payload))

    def relay_awareness(self, room: Room, client: Client, ids: list[int] | set[int]) -> None:
        throttle = client.relay
        throttle.ids.update(ids)
        if throttle.task is None or throttle.task.done():
            throttle.task = asyncio.ensure_future(self._flush(room, throttle))

    async def _flush(self, room: Room, throttle: relay.Throttle) -> None:
        """Send a client's pending awareness ids, at most once per ``relay.INTERVAL``."""
        loop = asyncio.get_running_loop()
        while throttle.ids:
            if (wait := throttle.next_at - loop.time()) > 0:
                await asyncio.sleep(wait)
            ids, throttle.ids = sorted(i for i in throttle.ids if i in room.awareness.meta), set()
            throttle.next_at = loop.time() + relay.INTERVAL
            if not ids:
                continue
            update = room.awareness.encode_awareness_update(ids)
            if (payload := relay.encode(relay.Message(room.file_id, self.origin, update))) is not None:
                await self.publisher.notify(payload)

    def presence_changed(self, client: Client) -> None:
        if client.presence is not None:
            self._spawn(_quietly(presence.set_color_now, client.presence))

    def _on_awareness_notify(self, payload: str) -> None:
        message = relay.decode(payload)
        if message is None or message.origin == self.origin:
            return
        room = self.rooms.get(message.file_id)
        if room is None or not room.ready.is_set():
            return
        if message.query:  # another process opened this file: tell it who is here
            for client in list(room.clients):
                if client.awareness_ids:
                    self.relay_awareness(room, client, client.awareness_ids)
        elif message.update is not None:
            room.apply_remote_awareness(message.update)

    async def _maintain(self) -> None:
        """Every ``presence.HEARTBEAT_SECONDS``: refresh this process's presence rows and drop
        relayed awareness states that were not renewed."""
        while True:
            await asyncio.sleep(presence.HEARTBEAT_SECONDS)
            entries = [c.presence for room in list(self.rooms.values()) for c in room.clients if c.presence]
            if entries:
                await _quietly(presence.heartbeat_now, entries)
            before = time.monotonic() - relay.REMOTE_TIMEOUT
            for room in list(self.rooms.values()):
                room.expire_remote(before)

    # -- listener -------------------------------------------------------------------------------
    async def _ensure_listener(self) -> None:
        if self._listener is None or self._listener.done():
            self.listening.clear()
            self._listener = asyncio.create_task(self._listen())
        if self._maintainer is None or self._maintainer.done():
            self._maintainer = asyncio.create_task(self._maintain())
        await asyncio.wait_for(self.listening.wait(), timeout=15)

    async def _listen(self) -> None:
        connected_before = False
        while True:
            try:
                await self._listen_once(resync=connected_before)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - reconnect; rooms resync afterwards
                connected_before = connected_before or self.listening.is_set()
                log.warning("LISTEN ydoc failed; reconnecting", exc_info=True)
                self.listening.clear()
                await asyncio.sleep(1)

    async def _listen_once(self, resync: bool) -> None:
        url = settings.database_url
        async with await psycopg.AsyncConnection.connect(url, autocommit=True) as conn:
            await conn.execute("LISTEN ydoc")
            await conn.execute(f"LISTEN {relay.CHANNEL}")
            if resync:
                await self._resync_all()
            self.listening.set()
            async for note in conn.notifies():
                if note.channel == relay.CHANNEL:
                    self._on_awareness_notify(note.payload)
                else:
                    await self._on_notify(note.payload)

    async def _on_notify(self, payload: str) -> None:
        file_id, _, raw_id = payload.partition(":")
        room = self.rooms.get(file_id)
        if room is None or not raw_id.isdigit():
            return
        update_id = int(raw_id)
        if update_id in room.own_ids:  # written by this room
            del room.own_ids[update_id]
            return
        await room.ready.wait()
        update = await asyncio.to_thread(_fetch, update_id)
        if update is None:
            await room.resync()
        else:
            room.apply_remote(update)

    async def _resync_all(self) -> None:
        for room in list(self.rooms.values()):
            if room.ready.is_set():
                await room.resync()
                self._notify(relay.Message(room.file_id, self.origin, query=True))


async def _quietly(fn: Callable[..., Any], *args: Any) -> None:
    """Run a presence write in a thread; a database hiccup only costs presence accuracy."""
    try:
        await asyncio.to_thread(fn, *args)
    except Exception:  # noqa: BLE001
        log.warning("presence update failed", exc_info=True)


_managers: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, RoomManager] = weakref.WeakKeyDictionary()


def manager() -> RoomManager:
    loop = asyncio.get_running_loop()
    found = _managers.get(loop)
    if found is None:
        found = _managers[loop] = RoomManager()
    return found


async def _handle_one(room: Room, client: Client, data: bytes, limit: RateLimit) -> bool:
    """Handle one message of ``client``; False when this client's socket is done."""
    if len(data) > MAX_MESSAGE_BYTES:
        log.info("ydoc client sent %d bytes; closing it", len(data))
        client.kick(CLOSE_TOO_LARGE)
        return False
    if (wait := limit.delay(len(data))) > 0:
        await asyncio.sleep(wait)
    try:
        await room.handle(client, data)
    except BadMessage as exc:
        log.info("ydoc room %s: undecodable message (%s); closing that client", room.file_id, exc)
        client.kick(CLOSE_BAD_MESSAGE)
        return False
    return not client.closed


async def serve(ws: Socket, receive: Callable[[], Awaitable[bytes | None]], file_id: str,
                actor: Actor, can_write: bool,
                watch: Callable[[Client], Awaitable[None]] | None = None,
                entry: presence.Presence | None = None) -> None:
    """Serve one accepted websocket until ``receive`` returns None (disconnect) or the client is
    closed. ``watch(client)`` runs alongside (access re-checks) and is cancelled at the end;
    ``entry`` is the socket's project presence (written on join, deleted on leave)."""
    rooms = manager()
    room = await rooms.join(file_id)
    client = Client(ws, actor, can_write, entry)
    if entry is not None:
        entry.file_id = file_id
        await _quietly(presence.join_now, entry)
    room.add(client)
    watcher = asyncio.create_task(watch(client)) if watch else None
    limit = RateLimit()
    try:
        while (data := await receive()) is not None:
            try:
                if not await _handle_one(room, client, data, limit):
                    return
            except Exception:
                log.exception("ydoc room %s failed to handle a message", file_id)
                await room.close_all()
                if rooms.rooms.get(file_id) is room:
                    rooms.rooms.pop(file_id, None)
                return
    finally:
        if watcher is not None:
            watcher.cancel()
        await room.remove(client)
        if entry is not None:
            await _quietly(presence.leave_now, entry)
        rooms.release(room)
