"""Guard: the websocket speaks y-websocket; two clients and a server-side write converge.

Runs the real app under uvicorn with a y-websocket client built from pycrdt. Access is
stubbed (``_resolve_viewer``) so the room logic is tested independent of the projects stream.
"""
# ruff: noqa: F811

from __future__ import annotations

import asyncio
import socket
import threading
import time
from dataclasses import dataclass

import pytest
import uvicorn
from db_fixtures import temp_db  # noqa: F401
from pycrdt import Doc, Text
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed
from ydocs_helpers import EDITOR, new_project, new_text_file, read

from sqa_papers import db
from sqa_papers.api.routes import ydoc_ws
from sqa_papers.ydocs import Actor, protocol, rooms, service


@dataclass
class FakeViewer:
    role: str

    def can(self, min_role: str) -> bool:
        order = ["viewer", "commenter", "editor", "owner"]
        return order.index(self.role) >= order.index(min_role)

    def actor(self) -> Actor:
        return Actor("user")


def _fake_viewer(websocket, project_id):
    role = websocket.query_params.get("role", "")
    if role not in ("viewer", "commenter", "editor", "owner"):
        raise PermissionError("no access")
    return FakeViewer(role)


@pytest.fixture
def server(temp_db, monkeypatch):
    from sqa_papers.api.app import create_app

    monkeypatch.setattr(ydoc_ws, "_resolve_viewer", _fake_viewer)
    monkeypatch.setattr(rooms, "IDLE_SECONDS", 0.0)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(create_app(with_mcp=False), port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    while not srv.started:
        time.sleep(0.05)
    yield f"ws://127.0.0.1:{port}/api"
    srv.should_exit = True
    thread.join(10)


class YClient:
    """A minimal y-websocket client: sync on connect, send local changes, apply remote ones."""

    def __init__(self, ws) -> None:
        self.ws, self.doc = ws, Doc()
        self.text = self.doc.get("content", type=Text)
        self.outgoing: list[bytes] = []
        self.doc.observe(lambda e: self.outgoing.append(e.update))
        self.task = asyncio.create_task(self._receive())

    @classmethod
    async def open(cls, url: str) -> YClient:
        client = cls(await connect(url))
        await client.ws.send(protocol.sync_step1(client.doc.get_state()))
        return client

    async def _receive(self) -> None:
        async for data in self.ws:
            message = protocol.parse(data)
            if message.kind == protocol.MSG_SYNC and message.sub == protocol.SYNC_STEP1:
                await self.ws.send(protocol.sync_step2(self.doc.get_update(message.payload)))
            elif message.kind == protocol.MSG_SYNC:
                self.doc.apply_update(message.payload)
                self.outgoing.clear()

    async def append(self, chunk: str) -> None:
        self.text += chunk
        for update in self.outgoing:
            await self.ws.send(protocol.sync_update(update))
        self.outgoing.clear()

    async def close(self) -> None:
        await self.ws.close()
        self.task.cancel()


async def until(check, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise AssertionError("timed out waiting for convergence")
        await asyncio.sleep(0.05)


def _server_write(file_id: str, text: str) -> None:
    with db.connection() as conn:
        service.replace_text(conn, file_id, text, EDITOR)


def test_two_editors_and_a_server_write_converge(server):
    project = new_project()
    file_id = new_text_file(project, "Start.")
    url = f"{server}/projects/{project['id']}/ws/{file_id}?role="

    async def scenario() -> None:
        a = await YClient.open(url + "editor")
        b = await YClient.open(url + "editor")
        await until(lambda: str(a.text) == str(b.text) == "Start.")
        await a.append(" Von A.")
        await until(lambda: str(b.text) == "Start. Von A.")
        await b.append(" Von B.")
        await until(lambda: str(a.text) == "Start. Von A. Von B.")
        await asyncio.to_thread(_server_write, file_id, "Server. Start. Von A. Von B.")
        await until(lambda: str(a.text) == str(b.text) == "Server. Start. Von A. Von B.")
        await a.close()
        await b.close()

    asyncio.run(scenario())
    assert read(file_id) == "Server. Start. Von A. Von B."


def test_a_viewer_syncs_but_cannot_write(server):
    project = new_project()
    file_id = new_text_file(project, "Read only.")
    url = f"{server}/projects/{project['id']}/ws/{file_id}?role="

    async def scenario() -> None:
        editor = await YClient.open(url + "editor")
        viewer = await YClient.open(url + "viewer")
        await until(lambda: str(viewer.text) == "Read only.")
        await viewer.append(" Vandalism.")
        await editor.append(" Edit.")
        await until(lambda: " Edit." in str(viewer.text))
        assert "Vandalism" not in str(editor.text)
        await editor.close()
        await viewer.close()

    asyncio.run(scenario())
    assert read(file_id) == "Read only. Edit."


def test_a_socket_without_access_or_for_a_foreign_file_is_refused(server):
    project, other = new_project(), new_project()
    foreign = new_text_file(other, "secret")

    async def close_code(url: str) -> int | None:
        async with connect(url) as ws:
            try:
                await ws.recv()
            except ConnectionClosed as closed:
                return closed.rcvd.code if closed.rcvd else None
        return None

    async def scenario() -> None:
        assert await close_code(f"{server}/projects/{project['id']}/ws/{foreign}?role=editor") == 4404
        own = await asyncio.to_thread(new_text_file, project, "mine")
        assert await close_code(f"{server}/projects/{project['id']}/ws/{own}?role=none") == 4401

    asyncio.run(scenario())
