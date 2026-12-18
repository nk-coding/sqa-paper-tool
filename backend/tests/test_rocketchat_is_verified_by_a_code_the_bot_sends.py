"""Guard (ADR 6 §5): a Rocket.Chat username is verified by a 6-digit code the bot sends there: the code
is the only message before verification, a wrong code counts as an attempt (5 at most), a code expires
after 15 minutes, and a new request replaces the old code."""
# ruff: noqa: F811

import re

from db_fixtures import app, temp_db  # noqa: F401
from notify_support import channels_on, reply, sent, sweep, team, thread

from sqa_papers import db
from sqa_papers.notify import channels

RC = "/api/me/notify-channels/rocketchat"


def _code(username: str) -> str:
    return re.search(r"\b(\d{6})\b", sent(username)[-1].text).group(1)


def test_rocketchat_is_verified_by_a_code_the_bot_sends(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    listed = anna.get("/api/me/notify-channels").json()["channels"]
    rc = next(c for c in listed if c["channel"] == "rocketchat")
    assert rc["suggested_address"] == t["people"][0]["user"]["username"] and rc["verified"] is False
    assert anna.put(RC, json={"address": "@anna.rc"}).json()["address"] == "anna.rc"
    sweep()
    code = _code("anna.rc")
    wrong = "000000" if code != "000000" else "111111"
    assert anna.post(f"{RC}/verify", json={"secret": wrong}).status_code == 400
    assert anna.post(f"{RC}/verify", json={"secret": code}).json()["verified"] is True

    reply(ben, t, thread(anna, t, "Question")["id"], "Answer *bold* [x](http://evil)")
    sweep(minutes=11)
    message = sent("anna.rc")[-1]
    assert "Answer \\*bold\\* \\[x\\]\\(http://evil\\)" in message.markdown


def test_five_wrong_codes_or_fifteen_minutes_end_a_code(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app)
    anna = t["people"][0]["client"]
    anna.put(RC, json={"address": "anna.rc"})
    sweep()
    code = _code("anna.rc")
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(channels.CODE_ATTEMPTS):
        assert anna.post(f"{RC}/verify", json={"secret": wrong}).status_code == 400
    assert anna.post(f"{RC}/verify", json={"secret": code}).status_code == 410

    assert anna.post(f"{RC}/confirmation").status_code == 200
    sweep()
    fresh = _code("anna.rc")
    with db.connection() as conn:
        conn.execute("UPDATE notify_channels SET code_expires_at = now() - interval '1 second' "
                     "WHERE channel = 'rocketchat' AND address = 'anna.rc'")
    assert anna.post(f"{RC}/verify", json={"secret": fresh}).status_code == 410
