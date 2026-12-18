"""Guard (ADR 6 §4): the inbox lists a person's notifications newest first with an unread count; a row is
marked read alone or all at once; leaving the project hides its notifications; retention deletes read
notifications after 90 days and all after 180."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from notify_support import inbox, reply, team, thread

from sqa_papers import db
from sqa_papers.notify import inbox as box


def test_rows_are_read_one_by_one_or_all_at_once(app):
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    made = thread(anna, t, "First")
    for text in ("one", "two", "three"):
        reply(ben, t, made["id"], text)
    got = anna.get("/api/me/notifications").json()
    assert got["unread"] == 3 and [n["snippet"] for n in got["items"]] == ["three", "two", "one"]
    done = anna.post("/api/me/notifications/read", json={"ids": [got["items"][0]["id"]]})
    assert done.json() == {"unread": 2}
    assert [n["snippet"] for n in inbox(anna, unread=True)] == ["two", "one"]
    assert anna.post("/api/me/notifications/read", json={"all": True}).json() == {"unread": 0}
    assert len(inbox(anna)) == 3


def test_leaving_the_project_hides_its_notifications(app):
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    made = thread(ben, t, "Mine")
    reply(anna, t, made["id"], "Yours")
    assert len(inbox(ben)) == 1
    gone = anna.delete(f"{t['base']}/members/{t['people'][1]['user']['id']}")
    assert gone.status_code == 204, gone.text
    assert ben.get("/api/me/notifications").json() == {"items": [], "unread": 0}


def test_retention_forgets_old_notifications(app):
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    made = thread(anna, t, "Old")
    for text in ("read long ago", "unread long ago", "fresh"):
        reply(ben, t, made["id"], text)
    with db.connection() as conn:
        conn.execute("UPDATE notifications n SET created_at = now() - interval '100 days', read_at = now() "
                     "FROM notification_events e WHERE e.id = n.event_id AND e.snippet = 'read long ago'")
        conn.execute("UPDATE notifications n SET created_at = now() - interval '200 days' "
                     "FROM notification_events e WHERE e.id = n.event_id AND e.snippet = 'unread long ago'")
        box.purge(conn)
    assert [n["snippet"] for n in inbox(anna)] == ["fresh"]
