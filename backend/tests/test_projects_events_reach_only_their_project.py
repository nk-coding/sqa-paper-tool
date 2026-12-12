"""Guards: project events travel via NOTIFY to subscribers of that project only, as SSE frames."""
# ruff: noqa: F811

import asyncio

from db_fixtures import app, temp_db  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import events

PID = "00000000-0000-0000-0000-0000000000a1"
OTHER = "00000000-0000-0000-0000-0000000000b2"


def _publish(project_id: str, type: str, data: dict) -> None:
    with db.connection() as conn:
        events.publish(conn, project_id, type, data)


async def _collect(keepalive: float) -> list:
    stream = events.listen(PID, keepalive=keepalive)
    assert await anext(stream) is None  # subscribed
    await asyncio.to_thread(_publish, OTHER, "files", {"paths": ["other.tex"]})
    await asyncio.to_thread(_publish, PID, "files", {"paths": ["main.tex"]})
    got = [await asyncio.wait_for(anext(stream), 5)]
    got.append(await asyncio.wait_for(anext(stream), 5))  # silence → keep-alive marker
    await stream.aclose()
    return got


def test_subscribers_get_their_projects_events_and_keepalives(temp_db):
    got = asyncio.run(_collect(keepalive=0.5))
    assert got[0] == {"project_id": PID, "type": "files", "data": {"paths": ["main.tex"]}}
    assert got[1] is None


def test_frames_are_named_sse_events_and_big_payloads_are_truncated():
    frame = events.sse_frame({"type": "members", "data": {"user_id": "u"}})
    assert frame == 'event: members\ndata: {"user_id": "u"}\n\n'
    big = events.encode(PID, "files", {"paths": ["x" * 100] * 200})
    assert '"truncated": true' in big and len(big) < 8000
