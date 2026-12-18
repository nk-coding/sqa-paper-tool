"""Guard (ADR 6 §1, decision 7): only regular members receive. A signed-in account that comes through a
share link writes, is mentioned and takes part in a thread, and still receives nothing; what it writes
reaches the members as a guest's action (``via = guest``). Anonymous guests likewise."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from notify_support import inbox, kinds, reply, team, thread, watch

from sqa_papers import db
from sqa_papers.projects import share


def _link(t: dict, role: str = "commenter") -> str:
    with db.connection() as conn:
        owner = str(t["people"][0]["user"]["id"])
        return share.create_link(conn, t["pid"], role, "guests", None, owner)["token"]


def test_a_share_link_visitor_is_never_a_recipient(app):
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    watch(ben, t, "all")
    token = _link(t)
    visitor, account = signed_in(app)
    visitor.headers.update({"X-Share-Token": token})
    made = thread(visitor, t, "A visitor's question")
    assert [n["actor"]["via"] for n in inbox(ben)] == ["guest"]

    reply(anna, t, made["id"], f"@{account['username']} thanks, see above")
    visitor.headers.pop("X-Share-Token")
    assert inbox(visitor) == []  # neither as participant nor as mentioned
    assert ("comment.reply", "watching") in kinds(ben)


def test_an_anonymous_guest_acts_but_never_receives(app):
    t = team(app, "editor")
    anna, ben = (p["client"] for p in t["people"])
    guest = TestClient(app, headers={"X-Share-Token": _link(t), "X-Guest-Name": "Gast"})
    made = thread(guest, t, "From outside")
    reply(anna, t, made["id"], "Answer")
    assert inbox(ben) == [] and inbox(anna) == []  # participating: the guest is no participant to notify
    reply(guest, t, made["id"], "Thanks")
    assert [(n["kind"], n["actor"]["label"], n["actor"]["via"]) for n in inbox(anna)] == [
        ("comment.reply", "Gast", "guest")]
