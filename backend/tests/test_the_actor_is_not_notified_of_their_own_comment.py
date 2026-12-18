"""Guard (ADR 6 §1): the actor never hears of their own action; a reply reaches the thread's author and
everyone who wrote in it (participants), a new thread only members who watch *All activity*."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from notify_support import inbox, kinds, reply, team, thread, watch


def test_the_actor_is_not_notified_of_their_own_comment(app):
    t = team(app, "editor", "commenter")
    anna, ben, carla = (p["client"] for p in t["people"])
    made = thread(anna, t, "Is this the right baseline?")
    assert inbox(anna) == [] and inbox(ben) == [] and inbox(carla) == []  # participating: no new threads

    reply(ben, t, made["id"], "I think so.")
    assert kinds(anna) == [("comment.reply", "participant")]
    assert inbox(ben) == [] and inbox(carla) == []  # the actor, and someone who never wrote there

    reply(anna, t, made["id"], "Thanks.")
    assert kinds(ben) == [("comment.reply", "participant")]
    assert len(inbox(anna)) == 1  # still only Ben's reply


def test_a_watcher_hears_of_new_threads_but_not_of_their_own(app):
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    watch(anna, t, "all")
    watch(ben, t, "all")
    thread(anna, t, "A new question")
    assert inbox(anna) == []
    got = inbox(ben)
    assert [(n["kind"], n["reason"]) for n in got] == [("comment.thread", "watching")]
    row = got[0]
    assert row["project"]["id"] == t["pid"] and row["file_path"] == "main.tex"
    assert row["snippet"] == "A new question" and row["target"]["type"] == "thread"
    assert row["actor"]["via"] == "user" and row["actor"]["label"]
