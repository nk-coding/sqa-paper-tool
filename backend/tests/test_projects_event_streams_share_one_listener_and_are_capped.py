"""Guards: all event streams of a process share one ``LISTEN`` connection; a slow subscriber is
dropped instead of buffering forever; concurrent streams are capped per viewer and per project
(the route answers 429)."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

from __future__ import annotations

import asyncio

import httpx
import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from test_ydocs_two_browsers_and_the_server_share_one_live_room import server  # noqa: F401

from sqa_papers import db
from sqa_papers.config import settings
from sqa_papers.projects import events

PID = "00000000-0000-0000-0000-0000000000c3"


def _listen_connections() -> int:
    with db.connection() as conn:
        return conn.execute(
            "SELECT count(*) AS n FROM pg_stat_activity WHERE datname = current_database()"
            " AND query = %s", (f"LISTEN {events.CHANNEL}",),
        ).fetchone()["n"]


def test_many_subscribers_share_one_listen_connection(temp_db):
    async def scenario() -> int:
        streams = [events.listen(f"{PID[:-1]}{i}", keepalive=5) for i in range(6)]
        for stream in streams:
            assert await anext(stream) is None
        count = await asyncio.to_thread(_listen_connections)
        for stream in streams:
            await stream.aclose()
        assert not events.hub().subscribers
        return count

    assert asyncio.run(scenario()) == 1


def test_a_slow_subscriber_is_dropped(temp_db, monkeypatch):
    monkeypatch.setattr(events, "MAX_QUEUE", 3)

    async def scenario() -> list:
        sub = events.hub().subscribe(PID)
        for i in range(5):
            events.hub().deliver({"project_id": PID, "type": "files", "data": {"n": i}})
        got = [(await sub.get(1))["data"]["n"] for _ in range(3)]
        with pytest.raises(events.Dropped):
            await sub.get(1)
        sub.close()
        return got

    assert asyncio.run(scenario()) == [0, 1, 2]


def test_streams_are_capped_per_viewer_and_per_project(temp_db, monkeypatch):
    monkeypatch.setattr(events, "MAX_STREAMS_PER_PROJECT", 3)

    async def scenario() -> None:
        hub = events.hub()
        mine = [hub.subscribe(f"project-{i}", "user:a") for i in range(events.MAX_STREAMS_PER_VIEWER)]
        with pytest.raises(events.TooManyStreams):  # viewer full
            hub.subscribe("project-x", "user:a")
        mine[0].close()
        mine[0].close()  # idempotent
        mine[0] = hub.subscribe("project-x", "user:a")
        crowd = [hub.subscribe(PID, f"link:{i}") for i in range(3)]
        with pytest.raises(events.TooManyStreams):  # project full
            hub.subscribe(PID, "user:b")
        hub.subscribe(PID).close()  # internal subscribers (websockets) do not count
        crowd.pop().close()
        crowd.append(hub.subscribe(PID, "user:b"))
        for sub in mine + crowd:
            sub.close()
        assert not hub.per_identity and not hub.per_project and not hub.subscribers

    asyncio.run(scenario())


def test_the_route_answers_429_beyond_the_cap(server, app, monkeypatch):
    monkeypatch.setattr(events, "MAX_STREAMS_PER_VIEWER", 1)
    owner, _ = signed_in(app)
    pid = owner.post("/api/projects", json={"title": "Capped"}).json()["id"]
    url = server.replace("ws://", "http://") + f"/projects/{pid}/events"
    cookies = {settings.session_cookie: owner.cookies[settings.session_cookie]}

    async def scenario() -> int:
        async with httpx.AsyncClient(cookies=cookies, timeout=10) as http:
            async with http.stream("GET", url) as first:
                assert first.status_code == 200
                second = await http.get(url)
                assert second.json()["code"] == "too_many_streams"
                return second.status_code

    assert asyncio.run(scenario()) == 429
