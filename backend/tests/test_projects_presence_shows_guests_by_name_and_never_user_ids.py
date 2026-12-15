"""Guards: project presence (``presence`` SSE events) lists every live document socket of all API
processes under an opaque per-connection key, with the server's name for it (the user's display
name, a guest's guest name marked "(guest)"; never a name the browser claims), the cursor colour the
server stamped (never the browser's) and the file. It never carries user ids, so guests may receive
it. Rows of a dead process expire."""
# ruff: noqa: F811

from __future__ import annotations

import asyncio
import json
import re

import httpx
import pytest
from conftest import app_origin
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from live_api_processes import AwareClient, live_apis, until

from sqa_papers import db
from sqa_papers.config import settings
from sqa_papers.projects import events
from sqa_papers.ydocs import identity, presence, rooms


@pytest.fixture
def two_apis(temp_db, monkeypatch):
    monkeypatch.setattr(rooms, "IDLE_SECONDS", 0.0)
    with live_apis(2) as urls:
        yield urls


async def _presence_events(url: str, params: dict, seen: list[dict]) -> None:
    async with httpx.AsyncClient(timeout=30) as http, http.stream("GET", url, params=params) as resp:
        assert resp.status_code == 200
        event = None
        async for line in resp.aiter_lines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: ") and event == "presence":
                seen.append({"raw": line, **json.loads(line[6:])})


def _setup(app) -> tuple:
    owner, user = signed_in(app)
    pid = owner.post("/api/projects", json={"title": "Presence"}).json()["id"]
    files = owner.get(f"/api/projects/{pid}/files").json()
    file_id = next(f["id"] for f in files if f["path"] == "main.tex")
    link = owner.post(f"/api/projects/{pid}/share-links", json={"role": "editor"}).json()
    return owner, user, pid, file_id, link["token"]


def test_a_guest_sees_who_is_where_but_no_user_ids(two_apis, app):
    first, second = two_apis
    owner, user, pid, file_id, token = _setup(app)
    cookie = owner.cookies[settings.session_cookie]
    seen: list[dict] = []

    async def scenario() -> None:
        sse = asyncio.create_task(_presence_events(
            second.replace("ws://", "http://") + f"/projects/{pid}/events", {"share": token}, seen))
        await until(lambda: len(seen) >= 1)  # the stream starts with the current (empty) list
        assert seen[0]["users"] == []
        member = await AwareClient.open(f"{first}/projects/{pid}/ws/{file_id}",
                                        additional_headers={"Cookie": f"{settings.session_cookie}={cookie}",
                                                            "Origin": app_origin()})
        await member.set_state({"user": {"name": "The Boss", "color": "#ff0000"}})
        guest_url = f"{second}/projects/{pid}/ws/{file_id}?share={token}&guest=Gast%20Gustav"
        guest = await AwareClient.open(guest_url)
        await until(lambda: len(seen[-1]["users"]) == 2 and any(u["color"] for u in seen[-1]["users"]))
        last = seen[-1]
        names = sorted([user["display_name"], "Gast Gustav (guest)"])
        assert sorted(u["name"] for u in last["users"]) == names
        assert all(re.fullmatch(r"[0-9a-f]{16}", u["key"]) and u["file_id"] == file_id for u in last["users"])
        colour = {u["name"]: u["color"] for u in last["users"]}[user["display_name"]]
        assert colour in identity.PALETTE  # the server's colour, not the claimed #ff0000
        assert str(user["id"]) not in "".join(e["raw"] for e in seen)
        await member.close()
        await until(lambda: [u["name"] for u in seen[-1]["users"]] == ["Gast Gustav (guest)"])
        await guest.close()
        await until(lambda: seen[-1]["users"] == [])
        sse.cancel()

    asyncio.run(scenario())


def test_rows_without_a_heartbeat_expire(app, monkeypatch):
    owner, _, pid, file_id, _ = _setup(app)
    entry = presence.Presence(pid, "Crashed process", file_id)
    presence.join_now(entry)
    with db.connection() as conn:
        assert [u["name"] for u in presence.users(conn, pid)["users"]] == ["Crashed process"]
        conn.execute("UPDATE project_presence SET seen_at = now() - interval '1 hour' WHERE key = %s",
                     (entry.key,))
        assert presence.users(conn, pid)["users"] == []  # hidden at once, deleted by the sweep
    published: list[tuple] = []
    monkeypatch.setattr(events, "publish", lambda conn, p, t, d: published.append((p, t, d)))
    assert pid in presence.expire_now()
    assert (pid, "presence", {"users": [], "total": 0}) in published


def test_only_valid_cursor_colours_are_kept():
    assert presence.color_of({"user": {"color": "#30bced"}}) == "#30bced"
    assert presence.color_of({"user": {"color": "red; background: url(x)"}}) is None
    assert presence.color_of({"user": "x"}) is None and presence.color_of(None) is None
