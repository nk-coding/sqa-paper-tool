"""Guard: two presence changes made at the same moment (a member's cursor colour on one API
process, a guest joining on another) each publish the whole list. Without ordering, each
transaction reads the list without the other's uncommitted change and no event ever shows both;
the ``presence:<project>`` lock makes the later one wait and read the earlier one's commit."""
# ruff: noqa: F811

from __future__ import annotations

import threading
import time

from db_fixtures import app, signed_in, temp_db  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import events
from sqa_papers.ydocs import presence


def test_a_guest_joining_while_a_colour_changes_ends_on_both(app, monkeypatch):
    owner, _ = signed_in(app)
    pid = owner.post("/api/projects", json={"title": "Presence race"}).json()["id"]
    member = presence.Presence(pid, "The Boss")
    presence.join_now(member)
    published: list[dict] = []
    monkeypatch.setattr(events, "publish", lambda conn, p, t, d: published.append(d))

    guest = threading.Thread(target=presence.join_now, args=(presence.Presence(pid, "Gast Gustav"),))
    with db.connection() as conn:  # the colour change, still uncommitted while the guest joins
        member.color = "#ff0000"
        presence.set_color(conn, member)
        guest.start()
        time.sleep(0.5)
    guest.join(timeout=10)

    assert not guest.is_alive()
    last = published[-1]["users"]
    assert sorted(u["name"] for u in last) == ["Gast Gustav", "The Boss"]
    assert {u["name"]: u["color"] for u in last}["The Boss"] == "#ff0000"
