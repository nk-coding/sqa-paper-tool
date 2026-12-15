"""Live document websocket: ``GET /api/projects/{project_id}/ws/{file_id}`` (y-websocket protocol).

Browser: ``new WebsocketProvider(base + "/api/projects/" + pid + "/ws", fileId, doc, {params})``
with ``params.share`` (and ``params.guest``) for guests. Access follows
``sqa_papers.projects.access.viewer_for_ws`` (session cookie, share token, Bearer token);
viewers and commenters sync and show presence, but only editors' document updates are kept.
Generated files are read-only for everyone.

Access is re-checked while the socket is open: every ``events.RECHECK_SECONDS`` and on internal
``access`` project events (share link revoked, member removed or role changed). Lost access
closes the socket with 4401; a role below editor makes it read-only (and editor again writable).

Every socket is listed in the project presence (``ydocs.presence``) under an opaque per-connection
key with the viewer's display name (guests: "<guest name> (guest)", tokens "(agent)") and its cursor
colour. Both are stamped by the server into the socket's awareness state, and a socket may only update
its own awareness client id (``ydocs.identity``).
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, WebSocket

from ... import db
from ...projects import events
from ...ydocs import identity, presence, rooms

log = logging.getLogger(__name__)

router = APIRouter()

CLOSE_UNAUTHORIZED = 4401
CLOSE_NOT_FOUND = 4404
CLOSE_FORBIDDEN = 4403


def _resolve_viewer(websocket: WebSocket, project_id: str) -> Any:
    from ...projects.access import viewer_for_ws

    return viewer_for_ws(websocket, project_id)


async def ws_project_viewer(websocket: WebSocket, project_id: str) -> Any:
    """Auth gate for the websocket: the project viewer, or None (the endpoint closes the socket)."""
    try:
        uuid.UUID(project_id)
        return await asyncio.to_thread(_resolve_viewer, websocket, project_id)
    except Exception as exc:  # noqa: BLE001 - AccessDenied & co. close the socket
        log.debug("ydoc websocket denied: %s", exc)
        return None


ws_project_viewer.__auth_gate__ = True  # type: ignore[attr-defined]
ws_project_viewer.__tokens_ok__ = True  # type: ignore[attr-defined] - tokens may join (not the bib room)


def writable(viewer: Any, generated: bool) -> bool:
    """Whether this socket's document updates are kept: editors and owners (members or edit links)
    on non-generated files; viewers and commenters (comment links too) stay read-only."""
    return viewer.can("editor") and not generated


def _recheck_viewer(websocket: WebSocket, project_id: str) -> Any:
    """The viewer now (not audited), or None once access is gone."""
    from ...projects import access

    return access.recheck(project_id, access.credentials_from_ws(websocket))


async def _recheck(websocket: WebSocket, project_id: str, client: rooms.Client, generated: bool) -> bool:
    """Re-resolve the viewer; False (socket closed) once access is gone."""
    try:
        viewer = await asyncio.to_thread(_recheck_viewer, websocket, project_id)
    except Exception:  # noqa: BLE001 - a database hiccup keeps the socket; the next check decides
        log.warning("ydoc websocket access re-check failed", exc_info=True)
        return True
    if viewer is None:
        client.kick(CLOSE_UNAUTHORIZED)
        return False
    client.can_write = writable(viewer, generated)
    return True


def access_watch(websocket: WebSocket, project_id: str, generated: bool):
    """``rooms.serve`` watcher: re-check on ``access`` events and every ``RECHECK_SECONDS``."""

    async def watch(client: rooms.Client) -> None:
        sub = events.hub().subscribe(project_id, types={events.ACCESS})
        try:
            while True:
                try:
                    await sub.get(events.RECHECK_SECONDS)
                except events.Dropped:
                    sub.close()
                    sub = events.hub().subscribe(project_id, types={events.ACCESS})
                if not await _recheck(websocket, project_id, client, generated):
                    return
        finally:
            sub.close()

    return watch


def _text_file(project_id: str, file_id: str) -> dict | None:
    try:
        uuid.UUID(file_id)
    except ValueError:
        return None
    with db.connection() as conn:
        return conn.execute(
            "SELECT id, generated FROM project_files WHERE id = %s AND project_id = %s AND kind = 'text'",
            (file_id, project_id),
        ).fetchone()


async def _receive(websocket: WebSocket) -> bytes | None:
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            return None
        if message.get("bytes") is not None:
            return message["bytes"]


def _hidden_from(viewer: Any, file: dict) -> bool:
    """The live generated bibliography lists confidential papers: agent tokens and share-link guests
    read the filtered copy from the raw route instead of joining its room."""
    from ...writing.project import BIB_GENERATED, Who

    return file["generated"] == BIB_GENERATED and Who.of(viewer).is_external


@router.websocket("/projects/{project_id}/ws/{file_id}")
async def ydoc_socket(websocket: WebSocket, project_id: str, file_id: str,
                      viewer: Any = Depends(ws_project_viewer)) -> None:
    # Accept first, then close with a 44xx code: browsers only see close codes after the
    # handshake, and y-websocket stops reconnecting on 4400-4499.
    await websocket.accept()
    if viewer is None:
        await websocket.close(code=CLOSE_UNAUTHORIZED)
        return
    file = await asyncio.to_thread(_text_file, project_id, file_id)
    if file is None:
        await websocket.close(code=CLOSE_NOT_FOUND)
        return
    if _hidden_from(viewer, file):
        await websocket.close(code=CLOSE_FORBIDDEN)
        return
    can_write = writable(viewer, bool(file["generated"]))
    watch = access_watch(websocket, project_id, bool(file["generated"]))
    # The name others see is the server's: guests marked "(guest)", tokens "(agent)" (ADR 3 §9).
    entry = presence.Presence(project_id, identity.label(viewer)) if hasattr(viewer, "display_name") else None
    await rooms.serve(websocket, lambda: _receive(websocket), str(file["id"]), viewer.actor(), can_write,
                      watch=watch, entry=entry)
