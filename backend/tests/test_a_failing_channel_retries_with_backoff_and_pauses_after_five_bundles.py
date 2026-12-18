"""Guard (ADR 6 §6): a send that fails is retried after 1, 5 and 30 minutes, 2 and 12 hours, then the
delivery fails (the in-app inbox is unaffected); five failed bundles in a row pause the channel, the
account section says why, and saving the channel resumes it."""
# ruff: noqa: F811

from datetime import UTC, datetime, timedelta

from db_fixtures import app, temp_db  # noqa: F401
from notify_support import channels_on, directory_mail, inbox, reply, team, thread

from sqa_papers import db
from sqa_papers.notify import delivery, transports


class Refusing:
    calls = 0

    def send(self, address, message):
        Refusing.calls += 1
        raise transports.TransportError("550 mailbox unavailable")


def _row(address: str) -> dict:
    with db.connection() as conn:
        return conn.execute("SELECT status, attempts, next_attempt_at, error FROM notification_deliveries "
                            "WHERE address = %s AND kind = 'bundle' ORDER BY created_at DESC LIMIT 1",
                            (address,)).fetchone()


def test_a_failed_send_is_retried_with_backoff_then_fails(app, monkeypatch):
    channels_on(monkeypatch)
    monkeypatch.setattr(transports, "for_channel", lambda channel: Refusing())
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    address = directory_mail(t["people"][0]["user"])
    reply(ben, t, thread(anna, t, "Question")["id"], "Answer")
    now = datetime.now(UTC) + timedelta(minutes=11)
    delivery.sweep(now)
    for wait in delivery.BACKOFF:
        row = _row(address)
        assert row["status"] == "pending" and row["next_attempt_at"] == now + wait
        assert not delivery.send_next(now + wait - timedelta(seconds=1))  # not before its time
        now += wait
        assert delivery.send_next(now)
    row = _row(address)
    assert row["status"] == "failed" and row["attempts"] == 6 and "550" in row["error"]
    assert len(inbox(anna)) == 1


def test_five_failed_bundles_in_a_row_pause_the_channel_until_it_is_saved(app, monkeypatch):
    channels_on(monkeypatch)
    monkeypatch.setattr(transports, "for_channel", lambda channel: Refusing())
    monkeypatch.setattr(delivery, "BACKOFF", ())  # every first failure is final here
    monkeypatch.setattr(delivery, "QUIET", timedelta(0))
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    directory_mail(t["people"][0]["user"])
    made = thread(anna, t, "Question")
    for i in range(delivery.PAUSE_AFTER):
        reply(ben, t, made["id"], f"Answer {i}")
        delivery.sweep(datetime.now(UTC) + timedelta(seconds=1))
    mail = next(c for c in anna.get("/api/me/notify-channels").json()["channels"] if c["channel"] == "mail")
    assert mail["paused"] is True and "550" in mail["pause_reason"]
    reply(ben, t, made["id"], "While paused")
    calls = Refusing.calls
    assert delivery.sweep(datetime.now(UTC) + timedelta(seconds=1))["planned"] == 0
    assert Refusing.calls == calls

    resumed = anna.put("/api/me/notify-channels/mail", json={})
    assert resumed.status_code == 200 and resumed.json()["paused"] is False
