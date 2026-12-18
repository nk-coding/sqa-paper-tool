"""Guard (ADR 6 §8): with Rocket.Chat configured the worker posts as the bot (personal access token in
``X-User-Id``/``X-Auth-Token``): ``im.create`` with the person's username, then ``chat.postMessage`` to that
room with the escaped Markdown. A refusal is retried later and its error never shows the token. Tested
against an in-process Rocket.Chat REST server (``notify_fakes.py``)."""
# ruff: noqa: F811

import re
from dataclasses import replace

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from notify_fakes import fake_rocketchat
from notify_support import channels_on, reply, sweep, team, thread

from sqa_papers import config
from sqa_papers.notify import transports
from sqa_papers.notify.rocketchat import RocketChatTransport

RC = "/api/me/notify-channels/rocketchat"


def _server(monkeypatch, url: str) -> None:
    bot = {"rocketchat_bot_user_id": "bot-id", "rocketchat_bot_token": "bot-secret"}
    monkeypatch.setattr(config, "settings", replace(config.settings, rocketchat_url=url, **bot))


def test_rocketchat_messages_go_to_the_persons_direct_room(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    with fake_rocketchat() as rc:
        _server(monkeypatch, rc.url)
        assert isinstance(transports.for_channel("rocketchat"), RocketChatTransport)
        anna.put(RC, json={"address": "anna.rc"})
        sweep()
        (create_path, headers, create), (post_path, _, post) = rc.calls
        assert (create_path, create) == ("/api/v1/im.create", {"username": "anna.rc"})
        assert headers["X-User-Id"] == "bot-id" and headers["X-Auth-Token"] == "bot-secret"
        assert post_path == "/api/v1/chat.postMessage" and post["roomId"] == "dm-anna.rc"
        code = re.search(r"\b(\d{6})\b", post["text"]).group(1)
        assert anna.post(f"{RC}/verify", json={"secret": code}).json()["verified"] is True

        reply(ben, t, thread(anna, t, "Question")["id"], "@ben said *this*")
        sweep(minutes=11)
        text = rc.calls[-1][2]["text"]
    assert "@⁠ben said \\*this\\*" in text and f"/p/{t['pid']}/files?thread=" in text


def test_a_refusal_raises_without_the_token(monkeypatch):
    with fake_rocketchat(fail="im.create") as rc:
        _server(monkeypatch, rc.url)
        with pytest.raises(transports.TransportError) as refused:
            RocketChatTransport().send("nobody", transports.Message(subject="s", text="t"))
    assert "error-invalid-user" in str(refused.value) and "bot-secret" not in str(refused.value)
