"""Guard (ADR 6 §8, RFC 8058): every notification mail carries a signed one-click unsubscribe link, the
only public notification route. ``GET`` only asks (mail scanners prefetch links), ``POST`` switches
that person's mail channel off and nothing else; a forged or altered token changes nothing."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from notify_support import channels_on, directory_mail, reply, sent, sweep, team, thread

from sqa_papers.notify import unsubscribe


def _cadences(client) -> dict:
    return {c["channel"]: c["cadence"] for c in client.get("/api/me/notify-channels").json()["channels"]}


def test_the_unsubscribe_link_switches_off_only_its_channel(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    address = directory_mail(t["people"][0]["user"])
    directory_mail(t["people"][1]["user"])
    anna.put("/api/me/notify-channels/rocketchat", json={"cadence": "hourly"})
    reply(ben, t, thread(anna, t, "Question")["id"], "Answer")
    sweep(minutes=11)
    link = sent(address)[-1].unsubscribe_url
    assert link and f"{t['people'][0]['user']['id']}.mail." in link
    token = link.split("t=", 1)[1]

    stranger = TestClient(app)  # a mail client: no session
    asked = stranger.get("/api/notify/unsubscribe", params={"t": token})
    assert asked.status_code == 200 and "<form method=\"post\"" in asked.text
    assert _cadences(anna) == {"mail": "soon", "rocketchat": "hourly"}
    done = stranger.post("/api/notify/unsubscribe", params={"t": token},
                         data={"List-Unsubscribe": "One-Click"})
    assert done.status_code == 200
    assert _cadences(anna) == {"mail": "off", "rocketchat": "hourly"}
    assert _cadences(ben)["mail"] == "soon"


def test_a_forged_token_changes_nothing(app):
    t = team(app, "editor")
    anna = t["people"][0]["client"]
    directory_mail(t["people"][1]["user"])
    ben_id = str(t["people"][1]["user"]["id"])
    real = unsubscribe.token(str(t["people"][0]["user"]["id"]), "mail")
    for forged in (f"{ben_id}.mail.{real.rsplit('.', 1)[1]}", f"{ben_id}.mail.", "nonsense", ""):
        assert TestClient(app).post("/api/notify/unsubscribe", params={"t": forged}).status_code == 400
    assert t["people"][1]["client"].get("/api/me/notify-channels").json()["channels"][0]["cadence"] == "soon"
    assert anna.get("/api/me/notify-channels").status_code == 200
