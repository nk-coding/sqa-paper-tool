"""Helpers for guards that need several API "processes": each ``LiveApi`` is a separate app under its
own uvicorn server (own thread, own event loop, so its own ``RoomManager`` and event hub), all
sharing the test database. Plus a y-websocket client that also speaks awareness."""

from __future__ import annotations

import asyncio
import socket
import threading
import time
from contextlib import contextmanager

import uvicorn
from pycrdt import Awareness, Doc, Text
from websockets.asyncio.client import connect

from sqa_papers.ydocs import protocol


@contextmanager
def live_apis(count: int):
    """``count`` running app instances; yields their ``ws://127.0.0.1:<port>/api`` base URLs."""
    from sqa_papers.api.app import create_app

    servers, threads, urls = [], [], []
    for _ in range(count):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        srv = uvicorn.Server(uvicorn.Config(create_app(with_mcp=False), port=port, log_level="warning"))
        thread = threading.Thread(target=srv.run, daemon=True)
        thread.start()
        servers.append(srv)
        threads.append(thread)
        urls.append(f"ws://127.0.0.1:{port}/api")
    try:
        for srv in servers:
            while not srv.started:
                time.sleep(0.05)
        yield urls
    finally:
        for srv in servers:
            srv.should_exit = True
        for thread in threads:
            thread.join(10)


class AwareClient:
    """A y-websocket client with a document and an awareness (its own state is ``local``)."""

    def __init__(self, ws) -> None:
        self.ws, self.doc = ws, Doc()
        self.text = self.doc.get("content", type=Text)
        self.awareness = Awareness(self.doc)
        self.awareness.set_local_state(None)
        self.task = asyncio.create_task(self._receive())

    @classmethod
    async def open(cls, url: str, **kwargs) -> AwareClient:
        client = cls(await connect(url, **kwargs))
        await client.ws.send(protocol.sync_step1(client.doc.get_state()))
        return client

    async def _receive(self) -> None:
        async for data in self.ws:
            message = protocol.parse(data)
            if message.kind == protocol.MSG_SYNC and message.sub == protocol.SYNC_STEP1:
                await self.ws.send(protocol.sync_step2(self.doc.get_update(message.payload)))
            elif message.kind == protocol.MSG_SYNC:
                self.doc.apply_update(message.payload)
            elif message.kind == protocol.MSG_AWARENESS:
                self.awareness.apply_awareness_update(message.payload, "server")

    async def set_state(self, state: dict | None) -> None:
        self.awareness.set_local_state(state)
        own = self.awareness.client_id
        await self.ws.send(protocol.awareness(self.awareness.encode_awareness_update([own])))

    def others(self) -> dict[int, dict]:
        return {k: v for k, v in self.awareness.states.items() if k != self.awareness.client_id}

    async def close(self) -> None:
        await self.ws.close()
        self.task.cancel()


async def until(check, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError("timed out")
        await asyncio.sleep(0.05)
