"""Members join by invitation (ADR 3 §11, docs/develop/auth.md).

The owner invites a user with a role; the invitee accepts or declines. Only accepting inserts the
``project_members`` row, so a pending invitee has no access at all and the project is not in their
list. Accept, decline and the owner's withdraw delete the invitation; inviting the same person again
replaces the pending one (role, inviter, time). Agent tokens neither invite nor answer
(docs/develop/agent-parity.md).
"""

from __future__ import annotations

from . import events
from .errors import Conflict, Invalid, NotFound
from .registry import member_role, require_project, to_api

INVITE_ROLES = ("editor", "commenter", "viewer")


class NotAMember(NotFound):
    code = "not_a_member"


def require_member(conn, project_id: str, user_id: str) -> None:
    """``PUT /members/{user_id}`` changes roles only: a non-member is invited instead."""
    if member_role(conn, project_id, user_id) is None:
        raise NotAMember("not a member of the project; invite them (POST /invitations)")


def _check_invitee(conn, project_id: str, invitee_id: str) -> None:
    project = require_project(conn, project_id)
    if str(project["owner_id"]) == str(invitee_id) or member_role(conn, project_id, invitee_id):
        raise Conflict("already a member of the project")
    if not conn.execute("SELECT 1 FROM users WHERE id = %s AND NOT disabled", (invitee_id,)).fetchone():
        raise NotFound("no such user")


def invite(conn, project_id: str, invitee_id: str, role: str, inviter_id: str) -> dict:
    """Create (or renew) the pending invitation of a non-member; announced as a ``members`` event."""
    if role not in INVITE_ROLES:
        raise Invalid("role must be editor, commenter or viewer")
    _check_invitee(conn, project_id, invitee_id)
    row = conn.execute(
        "INSERT INTO project_invitations (project_id, invitee_id, role, inviter_id) VALUES (%s, %s, %s, %s)"
        " ON CONFLICT (project_id, invitee_id) DO UPDATE SET role = EXCLUDED.role,"
        " inviter_id = EXCLUDED.inviter_id, created_at = now() RETURNING id",
        (project_id, invitee_id, role, inviter_id),
    ).fetchone()
    events.publish(conn, project_id, "members", {"invitations": True})
    return next(i for i in list_for_project(conn, project_id) if i["id"] == str(row["id"]))


def list_for_project(conn, project_id: str) -> list[dict]:
    """Pending invitations of one project (the owner's view in Share & members), newest first."""
    rows = conn.execute(
        "SELECT i.id, i.invitee_id, i.role, i.created_at, u.username, u.display_name,"
        " coalesce(nullif(v.display_name, ''), v.username) AS inviter_name"
        " FROM project_invitations i JOIN users u ON u.id = i.invitee_id"
        " LEFT JOIN users v ON v.id = i.inviter_id"
        " WHERE i.project_id = %s ORDER BY i.created_at DESC, u.username",
        (project_id,),
    ).fetchall()
    return [{"id": str(r["id"]), "user_id": str(r["invitee_id"]), "username": r["username"],
             "display_name": r["display_name"] or r["username"], "role": r["role"],
             "invited_by": r["inviter_name"] or "", "created_at": r["created_at"]} for r in rows]


def list_for_user(conn, user_id: str) -> list[dict]:
    """The caller's pending invitations (projects page): project title and owner, role, inviter."""
    rows = conn.execute(
        "SELECT i.id, i.role, i.created_at, p.id AS project_id, p.title,"
        " coalesce(nullif(o.display_name, ''), o.username) AS owner_name,"
        " coalesce(nullif(v.display_name, ''), v.username) AS inviter_name"
        " FROM project_invitations i JOIN projects p ON p.id = i.project_id"
        " JOIN users o ON o.id = p.owner_id LEFT JOIN users v ON v.id = i.inviter_id"
        " WHERE i.invitee_id = %s ORDER BY i.created_at DESC",
        (user_id,),
    ).fetchall()
    return [{"id": str(r["id"]), "project": {"id": str(r["project_id"]), "title": r["title"],
                                             "owner": {"display_name": r["owner_name"] or ""}},
             "role": r["role"], "invited_by": r["inviter_name"] or "", "created_at": r["created_at"]}
            for r in rows]


def withdraw(conn, project_id: str, invitation_id: str) -> None:
    """The owner takes a pending invitation back."""
    gone = conn.execute("DELETE FROM project_invitations WHERE id = %s AND project_id = %s RETURNING id",
                        (invitation_id, project_id)).fetchone()
    if gone is None:
        raise NotFound("no such invitation")
    events.publish(conn, project_id, "members", {"invitations": True})


def _take(conn, invitation_id: str, user_id: str) -> dict:
    """Delete the caller's own invitation and return it; someone else's is 404 like a missing one."""
    row = conn.execute(
        "DELETE FROM project_invitations WHERE id = %s AND invitee_id = %s RETURNING project_id, role",
        (invitation_id, user_id),
    ).fetchone()
    if row is None:
        raise NotFound("no such invitation")
    return row


def accept(conn, invitation_id: str, user_id: str) -> dict:
    """Join the project with the invited role; returns the project as the new member sees it."""
    row = _take(conn, invitation_id, user_id)
    project_id = str(row["project_id"])
    conn.execute(
        "INSERT INTO project_members (project_id, user_id, role) VALUES (%s, %s, %s)"
        " ON CONFLICT (project_id, user_id) DO NOTHING",
        (project_id, user_id, row["role"]),
    )
    role = member_role(conn, project_id, user_id)
    events.publish(conn, project_id, "members", {"user_id": str(user_id), "role": role})
    events.publish_access(conn, project_id, user_id=user_id)
    return to_api(require_project(conn, project_id), role)


def decline(conn, invitation_id: str, user_id: str) -> None:
    row = _take(conn, invitation_id, user_id)
    events.publish(conn, str(row["project_id"]), "members", {"invitations": True})
