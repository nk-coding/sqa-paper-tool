"""Guard (ADR 6 §5, §6) against noise from untrusted editors and against using the app to message
strangers: at most 12 bundles per person and channel in an hour (the rest wait for a later sweep), and
at most 5 confirmation messages per person and day."""
# ruff: noqa: F811

from datetime import UTC, datetime, timedelta

from db_fixtures import add_member, app, signed_in, temp_db  # noqa: F401
from notify_support import channels_on, directory_mail, sent, team, thread, watch

from sqa_papers.notify import delivery


def test_at_most_twelve_messages_an_hour(app, monkeypatch):
    channels_on(monkeypatch)
    ben_client, ben = signed_in(app)
    address = directory_mail(ben)
    for i in range(delivery.PER_HOUR + 2):  # Ben watches 14 projects; each gets a new thread
        t = team(app)
        owner = t["people"][0]["client"]
        add_member(owner, t["pid"], ben["id"])
        watch(ben_client, t, "all")
        thread(owner, t, f"Thread {i}")
    now = datetime.now(UTC) + timedelta(minutes=11)
    assert delivery.sweep(now)["planned"] == delivery.PER_HOUR
    assert delivery.sweep(now + timedelta(minutes=30))["planned"] == 0
    assert delivery.sweep(now + timedelta(minutes=61))["planned"] == 2
    assert len(sent(address)) == delivery.PER_HOUR + 2


def test_at_most_five_confirmations_a_day(app, monkeypatch):
    channels_on(monkeypatch)
    client, _ = signed_in(app)
    for i in range(5):
        saved = client.put("/api/me/notify-channels/rocketchat", json={"address": f"someone{i}"})
        assert saved.status_code == 200, saved.text
    refused = client.put("/api/me/notify-channels/rocketchat", json={"address": "someone-else"})
    assert refused.status_code == 429
    assert client.post("/api/me/notify-channels/mail/confirmation").status_code == 409  # nothing to confirm
