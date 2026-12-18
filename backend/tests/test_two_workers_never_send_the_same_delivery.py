"""Guard (ADR 6 §6): deliveries are claimed with ``FOR UPDATE SKIP LOCKED`` and planned under an advisory
lock, so two workers sweeping at the same time never send one message twice."""
# ruff: noqa: F811

from datetime import UTC, datetime, timedelta

from db_fixtures import app, temp_db  # noqa: F401
from notify_support import channels_on, directory_mail, reply, sent, team, thread

from sqa_papers import db
from sqa_papers.notify import delivery


def test_two_workers_never_send_the_same_delivery(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    address = directory_mail(t["people"][0]["user"])
    reply(ben, t, thread(anna, t, "Question")["id"], "Answer")
    now = datetime.now(UTC) + timedelta(minutes=11)
    with db.connection() as first:
        assert delivery.plan(first, now) == 1
        with db.connection() as second:
            assert delivery.plan(second, now) == 0  # the first worker is planning
    with db.connection() as first:
        claimed = delivery._claim(first, now)
        assert claimed is not None
        assert not delivery.send_next(now)  # the second worker skips the locked row
    assert delivery.send_next(now) and not delivery.send_next(now)
    assert len(sent(address)) == 1
    with db.connection() as conn:
        assert delivery.plan(conn, now) == 0  # nothing planned twice
