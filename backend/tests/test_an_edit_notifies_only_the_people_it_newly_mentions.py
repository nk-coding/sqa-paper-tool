"""Guard (ADR 6 §2): mentions are stored per comment; editing a comment notifies only the members it newly
mentions (``comment.mention``), never one it mentioned before (also not after removing and re-adding the
name), and nobody else."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from notify_support import inbox, kinds, team, thread, watch


def _edit(client, t, comment_id: str, body: str) -> dict:
    done = client.patch(f"{t['base']}/comments/{comment_id}", json={"body": body})
    assert done.status_code == 200, done.text
    return done.json()


def test_an_edit_notifies_only_the_people_it_newly_mentions(app):
    t = team(app, "editor", "editor", "editor")
    anna, ben, carla, dora = (p["client"] for p in t["people"])
    ben_name, carla_name = (t["people"][i]["user"]["username"] for i in (1, 2))
    watch(dora, t, "all")
    made = thread(anna, t, f"@{ben_name} please look")
    cid = made["comments"][0]["id"]
    assert kinds(ben) == [("comment.thread", "mention")]
    assert len(inbox(dora)) == 1

    _edit(anna, t, cid, f"@{ben_name} and @{carla_name} please look")
    assert kinds(carla) == [("comment.mention", "mention")]
    assert len(inbox(ben)) == 1 and len(inbox(dora)) == 1  # not again, and no watcher noise

    _edit(anna, t, cid, "please look")
    shown = _edit(anna, t, cid, f"@{ben_name} @{carla_name} please look")
    assert len(inbox(ben)) == 1 and len(inbox(carla)) == 1
    assert {m["username"] for m in shown["comments"][0]["mentions"]} == {ben_name, carla_name}


def test_deleting_a_comment_takes_its_notifications_along(app):
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    made = thread(anna, t, f"@{t['people'][1]['user']['username']} look")
    assert len(inbox(ben)) == 1
    gone = anna.delete(f"{t['base']}/comments/{made['comments'][0]['id']}")
    assert gone.status_code == 204, gone.text
    assert inbox(ben) == []
