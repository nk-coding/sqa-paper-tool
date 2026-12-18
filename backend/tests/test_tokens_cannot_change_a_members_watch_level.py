"""Guard (ADR 6 §3, §9; agent-parity row ``project.notify_level``): the watch level is the member's own
setting. A token of the member can neither read nor change it, nor can a share-link visitor; the member
changes only their own, and the inbox and the delivery channels live behind the session (tokens get
401)."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from notify_support import team

from sqa_papers import db
from sqa_papers.projects import share


def test_a_token_can_neither_read_nor_change_its_users_watch_level(app):
    t = team(app, "editor")
    anna = t["people"][0]["client"]
    token, _ = agent_client(app, anna, scopes=("projects:read", "projects:write"), project_id=t["pid"])
    url = f"{t['base']}/notify-level"
    assert token.get(url).status_code == 403
    assert token.put(url, json={"level": "off"}).status_code == 403
    assert anna.get(url).json() == {"level": "participating"}
    assert token.get("/api/me/notifications").status_code == 401
    assert token.post("/api/me/notifications/read", json={"all": True}).status_code == 401
    assert token.get("/api/me/notify-channels").status_code == 401
    assert token.put("/api/me/notify-channels/mail", json={"cadence": "off"}).status_code == 401


def test_a_member_sets_only_their_own_level_and_share_links_are_refused(app):
    t = team(app, "commenter")
    anna, ben = (p["client"] for p in t["people"])
    url = f"{t['base']}/notify-level"
    assert ben.put(url, json={"level": "all"}).json() == {"level": "all"}
    assert anna.get(url).json() == {"level": "participating"}
    assert ben.put(url, json={"level": "loud"}).status_code == 422
    with db.connection() as conn:
        link = share.create_link(conn, t["pid"], "editor", "guests", None, str(t["people"][0]["user"]["id"]))
    guest = TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": "Gast"})
    assert guest.put(url, json={"level": "off"}).status_code == 403
