"""Guard (ADR 6 §6): people who work in the app get no mail about what they have just seen. A notification
read in the app before its bundle is due is left out; one read after the bundle was queued but before it
went out is dropped at sending, and a bundle with nothing left is skipped, not sent."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from notify_support import channels_on, directory_mail, inbox, reply, sent, sweep, team, thread

from sqa_papers import db
from sqa_papers.notify import delivery


def _read_all(client) -> None:
    assert client.post("/api/me/notifications/read", json={"all": True}).status_code == 200


def test_a_notification_read_in_the_app_is_not_mailed(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    address = directory_mail(t["people"][0]["user"])
    made = thread(anna, t, "Is this the right baseline?")
    reply(ben, t, made["id"], "I think so.")
    assert len(inbox(anna, unread=True)) == 1
    _read_all(anna)
    assert sweep(minutes=11) == {"planned": 0, "handled": 0}
    assert sent(address) == []

    reply(ben, t, made["id"], "Second thought: no.")
    assert sweep(minutes=11)["planned"] == 1
    assert len(sent(address)) == 1 and "Second thought: no." in sent(address)[0].text


def test_a_bundle_read_after_it_was_queued_is_skipped(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    address = directory_mail(t["people"][0]["user"])
    made = thread(anna, t, "Is this the right baseline?")
    reply(ben, t, made["id"], "I think so.")
    with db.connection() as conn:
        assert delivery.plan(conn, delivery._now(None) + delivery.QUIET) == 1
    _read_all(anna)
    assert sweep(minutes=11)["handled"] == 1
    assert sent(address) == []
    with db.connection() as conn:
        row = conn.execute("SELECT status, error FROM notification_deliveries WHERE address = %s",
                           (address,)).fetchone()
    assert row["status"] == "skipped" and "read in the app" in row["error"]
