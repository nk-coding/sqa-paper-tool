"""The Rocket.Chat transport (ADR 6 §8): the bot's personal access token over the REST API (``httpx``).

``POST /api/v1/im.create {username}`` opens (or finds) the direct room with the person, then ``POST
/api/v1/chat.postMessage {roomId, text}`` posts the message's escaped Markdown there. The headers
``X-User-Id`` and ``X-Auth-Token`` carry the bot's id and token; they never appear in an error. The
server is ``ROCKETCHAT_URL`` from the operator; redirects are not followed.
"""

from __future__ import annotations

import httpx

from .. import config
from .transports import Message, TransportError

TIMEOUT = 20.0


def _call(client: httpx.Client, path: str, body: dict) -> dict:
    try:
        response = client.post(path, json=body)
    except httpx.HTTPError as exc:
        raise TransportError(f"Rocket.Chat {path}: {type(exc).__name__}") from None
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.status_code >= 400 or not data.get("success", False):
        reason = str(data.get("error") or data.get("errorType") or response.reason_phrase)[:200]
        raise TransportError(f"Rocket.Chat {path}: {response.status_code} {reason}")
    return data


class RocketChatTransport:
    def send(self, address: str, message: Message) -> None:
        s = config.settings
        headers = {"X-User-Id": s.rocketchat_bot_user_id, "X-Auth-Token": s.rocketchat_bot_token}
        with httpx.Client(base_url=s.rocketchat_url, headers=headers, timeout=TIMEOUT,
                          follow_redirects=False) as client:
            room = _call(client, "/api/v1/im.create", {"username": address}).get("room") or {}
            room_id = room.get("rid") or room.get("_id")
            if not room_id:
                raise TransportError("Rocket.Chat /api/v1/im.create: no room in the answer")
            text = message.markdown or message.text
            _call(client, "/api/v1/chat.postMessage", {"roomId": room_id, "text": text})
