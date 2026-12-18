"""Helpers for the notification guards (ADR 6): a project made through the API (its template's
``main.tex``) with an owner and further members, each a signed-in client, and short calls for threads,
the inbox and watch levels."""

from __future__ import annotations

from db_fixtures import add_member, signed_in
from fastapi.testclient import TestClient
from reorg_agents_support import project_of

from sqa_papers import db


def team(app, *roles: str) -> dict:
    """``{"pid", "fid", "base", "people": [{"client", "user"}…]}``: people[0] owns the project, the others
    hold ``roles``."""
    owner, user = signed_in(app)
    pid = project_of(owner, "Notified")
    people = [{"client": owner, "user": user}]
    for role in roles:
        client, member = signed_in(app)
        add_member(owner, pid, member["id"], role)
        people.append({"client": client, "user": member})
    with db.connection() as conn:
        fid = str(conn.execute("SELECT id FROM project_files WHERE project_id = %s AND path = 'main.tex'",
                               (pid,)).fetchone()["id"])
    return {"pid": pid, "fid": fid, "base": f"/api/projects/{pid}", "people": people}


def thread(client: TestClient, t: dict, body: str, start: int = 0, end: int = 9) -> dict:
    made = client.post(f"{t['base']}/threads",
                       json={"file_id": t["fid"], "start": start, "end": end, "body": body})
    assert made.status_code == 201, made.text
    return made.json()


def reply(client: TestClient, t: dict, thread_id: str, body: str) -> dict:
    made = client.post(f"{t['base']}/threads/{thread_id}/comments", json={"body": body})
    assert made.status_code == 201, made.text
    return made.json()


def inbox(client: TestClient, **query) -> list[dict]:
    got = client.get("/api/me/notifications", params=query)
    assert got.status_code == 200, got.text
    return got.json()["items"]


def kinds(client: TestClient) -> list[tuple[str, str]]:
    """``(kind, reason)`` of the client's notifications, oldest first."""
    return [(n["kind"], n["reason"]) for n in reversed(inbox(client))]


def watch(client: TestClient, t: dict, level: str) -> None:
    done = client.put(f"{t['base']}/notify-level", json={"level": level})
    assert done.status_code == 200, done.text


# Delivery (ADR 6 §5, §6): channels switched on with the log transport, a directory e-mail, a sweep at a
# later time, and what the log transport sent.

def channels_on(monkeypatch, mail: bool = True, rocketchat: bool = True) -> None:
    """Switch the external channels on; without a server the log transport sends (APP_ENV=test)."""
    from dataclasses import replace

    from sqa_papers import config
    from sqa_papers.notify import transports

    monkeypatch.setattr(config, "settings", replace(config.settings, app_env="test", notify_mail_enabled=mail,
                                                    notify_rocketchat_enabled=rocketchat))
    transports.SENT.clear()


def directory_mail(user: dict, address: str | None = None) -> str:
    """Give ``user`` a directory e-mail the way a sign-in does; their mail channel follows it."""
    from sqa_papers.notify import channels

    address = address or f"{user['username']}@example.org"
    with db.connection() as conn:
        conn.execute("UPDATE users SET email = %s WHERE id = %s", (address, user["id"]))
        channels.follow_directory(conn, user["id"], address)
    return address


def sweep(minutes: float = 0) -> dict:
    """One delivery sweep as if ``minutes`` had passed."""
    from datetime import UTC, datetime, timedelta

    from sqa_papers.notify import delivery

    return delivery.sweep(datetime.now(UTC) + timedelta(minutes=minutes))


def sent(address: str | None = None) -> list:
    """The log transport's messages (to ``address``)."""
    from sqa_papers.notify import transports

    return [m for ch, to, m in transports.SENT if address is None or to == address]
