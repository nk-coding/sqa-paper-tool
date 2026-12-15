"""Guards: awareness (cursors, names) crosses API processes through ``NOTIFY yawareness``.

Two app instances (separate uvicorn servers and event loops, one database) stand for two API
replicas. A browser on one sees the cursor of a browser on the other, also when it opens the file
later (the new room asks the others), and sees it disappear when that browser leaves. The name is the
server's stamp, never the one the browser claimed (``ydocs.identity``). Oversized
updates are dropped rather than split, and each client's relay is throttled. Access is stubbed.
"""
# ruff: noqa: F811

from __future__ import annotations

import asyncio

import pytest
from db_fixtures import temp_db  # noqa: F401
from live_api_processes import AwareClient, live_apis, until
from test_ydocs_two_browsers_and_the_server_share_one_live_room import _fake_viewer
from ydocs_helpers import new_project, new_text_file

from sqa_papers.api.routes import ydoc_ws
from sqa_papers.ydocs import relay, rooms


@pytest.fixture
def two_apis(temp_db, monkeypatch):
    monkeypatch.setattr(ydoc_ws, "_resolve_viewer", _fake_viewer)
    monkeypatch.setattr(rooms, "IDLE_SECONDS", 0.0)
    with live_apis(2) as urls:
        yield urls


def _cursor(name: str, anchor: int) -> dict:
    return {"user": {"name": name, "color": "#30bced"}, "cursor": {"anchor": anchor}}


def test_a_cursor_on_one_api_process_appears_on_the_other(two_apis):
    first, second = two_apis
    project = new_project()
    file_id = new_text_file(project, "Shared text.")
    path = f"/projects/{project['id']}/ws/{file_id}?role=editor"

    async def scenario() -> None:
        ada = await AwareClient.open(first + path)
        await ada.set_state(_cursor("Ada", 3))
        bob = await AwareClient.open(second + path)  # room created later: asks process one
        await until(lambda: [s["cursor"]["anchor"] for s in bob.others().values()] == [3])
        assert [s["user"]["name"] for s in bob.others().values()] != ["Ada"]  # stamped by the server
        await bob.set_state(_cursor("Bob", 7))
        await until(lambda: [s["cursor"]["anchor"] for s in ada.others().values()] == [7])
        await ada.set_state(_cursor("Ada", 9))
        await until(lambda: [s["cursor"]["anchor"] for s in bob.others().values()] == [9])
        await ada.close()
        await until(lambda: bob.others() == {})
        await bob.close()

    asyncio.run(scenario())


def test_oversized_awareness_updates_are_dropped_not_split():
    assert relay.encode(relay.Message("f", "o", b"x" * 5000)) is not None
    assert relay.encode(relay.Message("f", "o", b"x" * 6000)) is None
    message = relay.decode(relay.encode(relay.Message("f", "o", b"\x01\x02")))
    assert message == relay.Message("f", "o", b"\x01\x02")
    assert relay.decode('{"f": "x", "o": "y", "u": "not base64!"}') is None


def test_each_client_relays_at_most_once_per_interval(monkeypatch):
    sent: list[str] = []

    async def scenario() -> None:
        manager = rooms.RoomManager()

        async def notify(payload: str) -> None:
            sent.append(payload)

        monkeypatch.setattr(manager.publisher, "notify", notify)
        room = rooms.Room("file", manager)
        client = type("C", (), {"relay": relay.Throttle()})()
        for i in range(50):
            room.awareness.meta[i % 3] = {"clock": i, "lastUpdated": 0}
            manager.relay_awareness(room, client, [i % 3])
            await asyncio.sleep(0.005)
        await asyncio.sleep(relay.INTERVAL * 2)

    asyncio.run(scenario())
    # >= 0.25 s of changes at one relay per 0.1 s: a handful (timing slack for slow CI), not fifty
    assert 2 <= len(sent) <= 12
