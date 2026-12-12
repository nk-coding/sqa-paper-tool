"""Guard: an undecodable message (garbage state vector, malformed awareness, truncated frame) or an
oversized one closes only the socket that sent it; the room and its other clients keep working.
Each socket's messages are throttled by a token bucket."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from __future__ import annotations

import asyncio

from db_fixtures import temp_db  # noqa: F401
from test_ydocs_two_browsers_and_the_server_share_one_live_room import YClient, server, until  # noqa: F401
from ydocs_helpers import new_project, new_text_file, read

from sqa_papers.ydocs import lib0, protocol, rooms

GARBAGE_STATE_VECTOR = protocol.sync_step1(b"\xff\xff\xff\x07garbage")
GARBAGE_AWARENESS = lib0.var_uint(protocol.MSG_AWARENESS) + lib0.var_bytes(b"\x05\x01")
GARBAGE_UPDATE = protocol.sync_update(b"\xff\xff\xff\x07garbage")
TRUNCATED = b"\x00"


async def _close_code_after(url: str, garbage: bytes) -> int | None:
    bad = await YClient.open(url)
    await until(lambda: str(bad.text).startswith("Start."))
    await bad.ws.send(garbage)
    await until(lambda: bad.ws.close_code is not None)
    return bad.ws.close_code


def test_garbage_closes_only_the_sender_and_the_room_keeps_serving(server):
    project = new_project()
    file_id = new_text_file(project, "Start.")
    url = f"{server}/projects/{project['id']}/ws/{file_id}?role=editor"

    async def scenario() -> None:
        good = await YClient.open(url)
        await until(lambda: str(good.text) == "Start.")
        for n, garbage in enumerate((GARBAGE_STATE_VECTOR, GARBAGE_AWARENESS, GARBAGE_UPDATE, TRUNCATED)):
            assert await _close_code_after(url, garbage) == rooms.CLOSE_BAD_MESSAGE
            await good.append(suffix := f" {n}")
            await until(lambda s=suffix: read(file_id).endswith(s))
        assert good.ws.close_code is None
        late = await YClient.open(url)
        await until(lambda: str(late.text) == "Start. 0 1 2 3")
        await good.close()
        await late.close()

    asyncio.run(scenario())


def test_an_oversized_message_closes_the_socket(server):
    project = new_project()
    file_id = new_text_file(project, "Small.")
    url = f"{server}/projects/{project['id']}/ws/{file_id}?role=editor"

    async def scenario() -> None:
        client = await YClient.open(url)
        await client.ws.send(protocol.sync_update(b"\x00" * (rooms.MAX_MESSAGE_BYTES + 1)))
        await until(lambda: client.ws.close_code is not None)
        assert client.ws.close_code == rooms.CLOSE_TOO_LARGE

    asyncio.run(scenario())
    assert read(file_id) == "Small."


def test_the_token_bucket_slows_a_flood_down():
    limit = rooms.RateLimit(rate=10, burst=5)
    assert [limit.delay(10) for _ in range(5)] == [0.0] * 5
    assert 0.05 < limit.delay(10) <= 0.1
    big = rooms.RateLimit(rate=10, burst=100)
    assert big.delay(rooms.MAX_MESSAGE_BYTES) == 0.0 and big.tokens < 100 - 30  # size costs tokens
