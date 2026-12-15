"""Guards: live connections re-check access. Revoking a share link closes its document websocket
(4401), so does removing the member who created the link, a role below editor makes the socket
read-only, and removing a member ends their SSE stream."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from __future__ import annotations

import asyncio

import httpx
import pytest
from conftest import app_origin
from db_fixtures import add_member, app, signed_in, temp_db  # noqa: F401
from test_ydocs_two_browsers_and_the_server_share_one_live_room import YClient, server, until  # noqa: F401
from websockets.asyncio.client import connect
from ydocs_helpers import read

from sqa_papers.api.routes import ydoc_ws
from sqa_papers.config import settings
from sqa_papers.ydocs import protocol, rooms

REAL_RESOLVER = ydoc_ws._resolve_viewer


@pytest.fixture
def live(server, monkeypatch):
    """The uvicorn server with the real access resolver (``server`` stubs it)."""
    monkeypatch.setattr(ydoc_ws, "_resolve_viewer", REAL_RESOLVER)
    return server


def _project(app) -> tuple:
    owner, _ = signed_in(app)
    pid = owner.post("/api/projects", json={"title": "Live access"}).json()["id"]
    files = owner.get(f"/api/projects/{pid}/files").json()
    file_id = next(f["id"] for f in files if f["path"] == "main.tex")
    return owner, pid, file_id


def _member(app, owner, pid: str, role: str) -> tuple[dict, str]:
    member, user = signed_in(app)
    add_member(owner, pid, user["id"], role)
    return user, member.cookies[settings.session_cookie]


def _can_write(file_id: str) -> list[bool]:
    return [c.can_write for m in list(rooms._managers.values()) for r in list(m.rooms.values())
            if r.file_id == file_id for c in r.clients]


def test_revoking_a_share_link_closes_its_websocket(live, app):
    owner, pid, file_id = _project(app)
    link = owner.post(f"/api/projects/{pid}/share-links", json={"role": "editor"}).json()

    async def scenario() -> None:
        guest = await YClient.open(f"{live}/projects/{pid}/ws/{file_id}?share={link['token']}")
        await until(lambda: "documentclass" in str(guest.text))
        response = await asyncio.to_thread(owner.delete, f"/api/projects/{pid}/share-links/{link['id']}")
        assert response.status_code == 204
        await until(lambda: guest.ws.close_code is not None, timeout=5)
        assert guest.ws.close_code == ydoc_ws.CLOSE_UNAUTHORIZED

    asyncio.run(scenario())


def test_removing_a_links_creator_closes_the_links_websocket(live, app):
    owner, pid, file_id = _project(app)
    member, user = signed_in(app)
    add_member(owner, pid, user["id"], "editor")
    link = member.post(f"/api/projects/{pid}/share-links", json={"role": "viewer"}).json()

    async def scenario() -> None:
        guest = await YClient.open(f"{live}/projects/{pid}/ws/{file_id}?share={link['token']}")
        await until(lambda: "documentclass" in str(guest.text))
        response = await asyncio.to_thread(owner.delete, f"/api/projects/{pid}/members/{user['id']}")
        assert response.status_code == 204
        await until(lambda: guest.ws.close_code is not None, timeout=5)
        assert guest.ws.close_code == ydoc_ws.CLOSE_UNAUTHORIZED

    asyncio.run(scenario())


def test_a_member_demoted_to_viewer_can_no_longer_write(live, app):
    owner, pid, file_id = _project(app)
    user, cookie = _member(app, owner, pid, "editor")

    async def scenario() -> None:
        ws = await connect(f"{live}/projects/{pid}/ws/{file_id}",
                           additional_headers={"Cookie": f"{settings.session_cookie}={cookie}",
                                               "Origin": app_origin()})
        client = YClient(ws)
        await ws.send(protocol.sync_step1(client.doc.get_state()))
        await until(lambda: "documentclass" in str(client.text))
        await client.append("% one\n")
        await until(lambda: read(file_id).endswith("% one\n"))
        demote = {"role": "viewer"}
        await asyncio.to_thread(owner.put, f"/api/projects/{pid}/members/{user['id']}", json=demote)
        await until(lambda: _can_write(file_id) == [False], timeout=5)
        await client.append("% two\n")
        await asyncio.sleep(0.5)
        assert ws.close_code is None and not read(file_id).endswith("% two\n")
        await client.close()

    asyncio.run(scenario())


def test_removing_a_member_ends_their_event_stream(live, app):
    owner, pid, _ = _project(app)
    user, cookie = _member(app, owner, pid, "viewer")
    url = live.replace("ws://", "http://") + f"/projects/{pid}/events"

    async def scenario() -> list[str]:
        chunks: list[str] = []
        async with httpx.AsyncClient(cookies={settings.session_cookie: cookie}, timeout=10) as http:
            async with http.stream("GET", url) as response:
                assert response.status_code == 200
                stream = response.aiter_text()
                chunks.append(await anext(stream))  # sent once the server listens
                await asyncio.to_thread(owner.delete, f"/api/projects/{pid}/members/{user['id']}")
                async for chunk in stream:  # ends when the server closes the stream
                    chunks.append(chunk)
        return chunks

    chunks = asyncio.run(asyncio.wait_for(scenario(), 8))
    assert chunks[0].startswith("retry:")
    assert "event: access" not in "".join(chunks)  # internal events never reach browsers
