"""Guard (ADR 6 §2): ``@username`` is resolved only against the project's members. A mention of a member
notifies them (reason ``mention``, whatever their level short of *Off*) and is shown as a mention of that
member; a mention of an account that is not a member, or of a name nobody has, stays plain text and
notifies nobody."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from notify_support import inbox, kinds, team, thread, watch


def test_a_mention_of_a_non_member_notifies_nobody(app):
    t = team(app, "commenter")
    anna, ben = (p["client"] for p in t["people"])
    stranger, outsider = signed_in(app)
    made = thread(anna, t, f"Ask @{outsider['username']} and @nobody-at-all about it.")
    assert inbox(stranger) == [] and inbox(ben) == []
    assert all(c["mentions"] == [] for c in made["comments"])


def test_a_mention_of_a_member_notifies_them_even_on_mentions_only(app):
    t = team(app, "commenter", "viewer")
    anna, ben, carla = (p["client"] for p in t["people"])
    ben_user = t["people"][1]["user"]
    watch(ben, t, "mentions")
    made = thread(anna, t, f"@{ben_user['username'].upper()}, can you check the recall claim?")
    assert kinds(ben) == [("comment.thread", "mention")]
    assert inbox(carla) == []
    assert made["comments"][0]["mentions"] == [{"id": str(ben_user["id"]), "username": ben_user["username"],
                                                "display_name": ben_user["display_name"]}]

    watch(ben, t, "off")
    thread(anna, t, f"Again, @{ben_user['username']}.")
    assert len(inbox(ben)) == 1  # off means off
