"""@username mentions in comments (ADR 6 §2).

``@name`` is a sign-in username (the directory's; the user list is not secret, ADR 3 threat model). On
save a mention is resolved **only against the project's members**: anything else stays plain text and
notifies nobody (share-link visitors are never members, so they are never mentioned). Resolved mentions
are stored per comment (``comment_mentions``); rows only grow, so an edit notifies only the people it
newly mentions and never the same one twice. Readers get each comment's mentions that its text still
names, and the UI draws them as pills with the display name.
"""

from __future__ import annotations

import re

MENTION = re.compile(r"(?<![\w@.])@([a-z0-9][a-z0-9._-]*)", re.IGNORECASE)


def usernames(body: str) -> set[str]:
    """The lower-cased names after ``@`` (a trailing dot, dash or underscore ends the sentence, not the
    name)."""
    return {m.group(1).lower().rstrip("._-") for m in MENTION.finditer(body or "")}


def resolve(conn, project_id: str, body: str) -> set[str]:
    """User ids of the project's members the body mentions."""
    names = usernames(body)
    if not names:
        return set()
    rows = conn.execute("SELECT m.user_id FROM project_members m JOIN users u ON u.id = m.user_id "
                        "WHERE m.project_id = %s AND u.username = ANY(%s)", (str(project_id), sorted(names)))
    return {str(r["user_id"]) for r in rows}


def store(conn, comment_id: str, user_ids: set[str]) -> set[str]:
    """Remember the comment's mentions; returns the people it did not mention before."""
    if not user_ids:
        return set()
    rows = conn.execute("INSERT INTO comment_mentions (comment_id, user_id) SELECT %s, unnest(%s::uuid[]) "
                        "ON CONFLICT DO NOTHING RETURNING user_id", (str(comment_id), sorted(user_ids)))
    return {str(r["user_id"]) for r in rows}


def of_comments(conn, comments: list[dict]) -> dict[str, list[dict]]:
    """``{comment id: [{id, username, display_name}]}``: the stored mentions its text still names."""
    if not comments:
        return {}
    rows = conn.execute("SELECT cm.comment_id, u.id, u.username, u.display_name FROM comment_mentions cm "
                        "JOIN users u ON u.id = cm.user_id WHERE cm.comment_id = ANY(%s)",
                        ([c["id"] for c in comments],)).fetchall()
    named = {str(c["id"]): usernames(c["body"]) for c in comments}
    out: dict[str, list[dict]] = {}
    for r in rows:
        cid = str(r["comment_id"])
        if r["username"] in named.get(cid, set()):
            out.setdefault(cid, []).append({"id": str(r["id"]), "username": r["username"],
                                            "display_name": r["display_name"] or r["username"]})
    return out
