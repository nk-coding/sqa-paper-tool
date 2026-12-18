"""Guard (ADR 6 §6): *soon* sends one project's bundle once nothing new came for 10 minutes (2 with a
mention) or the oldest waited an hour; *hourly* and *daily* send what came before the top of the hour or
the chosen hour in the person's time zone. Several replies in a row become one message."""
# ruff: noqa: F811

from datetime import UTC, datetime, timedelta

from db_fixtures import app, temp_db  # noqa: F401
from notify_support import channels_on, directory_mail, reply, sent, sweep, team, thread

from sqa_papers.notify.delivery import due_bundles, slot

T0 = datetime(2026, 12, 18, 9, 30, tzinfo=UTC)


def _n(minutes_ago: float, project: str = "p1", reason: str = "participant") -> dict:
    return {"id": f"{project}-{minutes_ago}", "project_id": project, "reason": reason,
            "created_at": T0 - timedelta(minutes=minutes_ago)}


def _soon(rows) -> list[list[str]]:
    return [[r["id"] for r in g] for g in due_bundles({"cadence": "soon"}, rows, T0)]


def test_soon_waits_for_ten_quiet_minutes_two_with_a_mention_and_an_hour_at_most():
    assert _soon([_n(9)]) == []
    assert _soon([_n(10)]) == [["p1-10"]]
    assert _soon([_n(30), _n(3)]) == []  # still talking
    assert _soon([_n(30), _n(3, reason="mention")]) == [["p1-30", "p1-3"]]
    assert _soon([_n(61), _n(1)]) == [["p1-61", "p1-1"]]  # waited long enough
    assert _soon([_n(12, "p1"), _n(4, "p2")]) == [["p1-12"]]  # one bundle per project


def test_digests_take_what_came_before_their_hour_in_the_persons_time_zone():
    hourly = {"cadence": "hourly"}
    assert slot(hourly, T0) == datetime(2026, 12, 18, 9, 0, tzinfo=UTC)
    assert [[r["id"] for r in g] for g in due_bundles(hourly, [_n(40), _n(20)], T0)] == [["p1-40"]]
    daily = {"cadence": "daily", "daily_hour": 8, "timezone": "Europe/Berlin"}  # 07:00 UTC in winter
    assert slot(daily, T0) == datetime(2026, 12, 18, 7, 0, tzinfo=UTC)
    assert slot(daily, datetime(2026, 12, 18, 6, 59, tzinfo=UTC)) == datetime(2026, 12, 17, 7, 0, tzinfo=UTC)
    assert slot({**daily, "timezone": "UTC"}, T0) == datetime(2026, 12, 18, 8, 0, tzinfo=UTC)
    assert due_bundles(daily, [_n(60)], T0) == []  # came at 09:30 Berlin, after today's 08:00


def test_several_replies_in_a_row_become_one_message(app, monkeypatch):
    channels_on(monkeypatch)
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    address = directory_mail(t["people"][0]["user"])
    made = thread(anna, t, "Is this the right baseline?")
    for text in ("One.", "Two.", "Three."):
        reply(ben, t, made["id"], text)
    assert sweep(minutes=5)["planned"] == 0
    assert sweep(minutes=11)["planned"] == 1
    messages = sent(address)
    assert len(messages) == 1 and all(x in messages[0].text for x in ("One.", "Two.", "Three."))
    assert messages[0].unsubscribe_url and "3" in messages[0].subject
    assert sweep(minutes=30) == {"planned": 0, "handled": 0}  # nothing twice
