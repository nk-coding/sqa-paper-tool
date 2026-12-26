"""Flipping the confidential flag of a project paper or source (ADR 3 §3, §7).

- **People only.** Agent tokens and share-link guests never flip it (the routes refuse them first;
  docs/develop/agent-parity.md). Editors may, either way.
- **Un-flagging needs ``confirm``.** Without it the server answers 409 ``confirm_required`` naming what
  becomes visible (:data:`EXPOSED`): the browser shows that list and sends ``confirm: true`` after the
  person agreed. Marking confidential needs no confirmation.
- **Locked in copies.** A paper or source confidential in the project a copy was made from has
  ``confidential_locked``: it stays confidential (409 ``locked``).
- **Every flip is recorded**: one ``audit_log`` row (tool ``confidential:paper`` /
  ``confidential:source``, ``detail.confidential`` the new value), written in the flip's transaction so
  a flip that cannot be logged does not happen, and one ``git_snapshot`` job that commits the project
  history with a message naming the flip and the paper or source (empty commits allowed; its name
  and metadata are no secret, ADR 10). The owner reads the audit rows back as "Recent
  confidentiality changes" in the project settings (:func:`recent`).

Guard: tests/test_un_flagging_confidential_is_confirmed_audited_and_locked_in_copies.py.
"""

from __future__ import annotations

import json

from .. import jobs
from ..access import audit as audit_log
from ..access.common import AccessError
from ..sources import names

# Only the PDF / content is protected (ADR 10): everything else about it is visible already.
EXPOSED = ("agent tokens (its PDF and full text, not only capped excerpts)",
           "share-link guests (a source's content; no paper's)")
TOOLS = {"paper": "confidential:paper", "source": "confidential:source"}
RECENT = 20


def check(current: bool, wanted: bool, *, locked: bool, confirm: bool) -> bool:
    """Whether the flag changes; raises when the change is refused (locked, unconfirmed un-flag)."""
    if bool(current) == bool(wanted):
        return False
    if locked:
        raise AccessError("This stays confidential: it was confidential in the project this one was copied "
                          "from.", "locked", 409)
    if current and not wanted and not confirm:
        raise AccessError("Un-flagging makes it visible to " + ", ".join(EXPOSED) + ". Send confirm: true "
                          "once the person agreed.", "confirm_required", 409)
    return True


def _actor(conn, user_id: str) -> str:
    row = conn.execute("SELECT username, display_name FROM users WHERE id = %s", (user_id,)).fetchone()
    return (row["display_name"] or row["username"]) if row else "someone"


def _message(kind: str, label: str, confidential: bool, who: str) -> str:
    if confidential:
        return f"{kind.capitalize()} {label} was marked confidential (by {who})"
    return f"{kind.capitalize()} {label} is no longer confidential (by {who})"


def record(conn, project_id: str, user_id: str, kind: str, target_id: str, label: str,
           confidential: bool) -> None:
    """Write the flip to ``audit_log`` and queue its history commit (in the caller's transaction)."""
    detail = audit_log.clean_detail({"confidential": bool(confidential), "label": label})
    conn.execute(
        "INSERT INTO audit_log (user_id, tool, project_id, paper_id, source_id, detail)"
        " VALUES (%s, %s, %s, %s, %s, %s::jsonb)",
        (user_id, TOOLS[kind], project_id, target_id if kind == "paper" else None,
         target_id if kind == "source" else None, json.dumps(detail)))
    who = audit_log.clean_text(_actor(conn, user_id), 100)
    message = _message(kind, audit_log.clean_text(label, 200), confidential, who)
    jobs.enqueue("git_snapshot", {"project_id": str(project_id), "allow_empty": True, "message": message},
                 conn=conn)


def recent(conn, project_id: str, limit: int = RECENT) -> list[dict]:
    """The latest flips, newest first: ``{at, kind, id, label, confidential, by}``. Labels are the
    paper's title or the source's key and name as they are now."""
    rows = conn.execute(
        "SELECT a.at, a.tool, a.paper_id, a.source_id, a.detail, u.id AS user_id, u.username, u.display_name,"
        " p.title, s.key, s.name, s.detail AS source_detail"
        " FROM audit_log a LEFT JOIN users u ON u.id = a.user_id"
        " LEFT JOIN papers p ON p.id = a.paper_id LEFT JOIN sources s ON s.id = a.source_id"
        " WHERE a.project_id = %s AND a.tool = ANY(%s) ORDER BY a.at DESC, a.id DESC LIMIT %s",
        (str(project_id), list(TOOLS.values()), limit)).fetchall()
    return [_change(r) for r in rows]


def _change(r: dict) -> dict:
    paper = r["tool"] == TOOLS["paper"]
    source = f"{r['key']} · {names.full(r['name'], r['source_detail'])}" if r["key"] else None
    label = r["title"] if paper else source
    by = {"id": str(r["user_id"]), "username": r["username"], "display_name": r["display_name"]} \
        if r["user_id"] else None
    detail = r["detail"] or {}
    return {"at": r["at"].isoformat(), "kind": "paper" if paper else "source",
            "id": str(r["paper_id"] or r["source_id"] or ""), "label": label or detail.get("label"),
            "confidential": bool(detail.get("confidential")), "by": by}
