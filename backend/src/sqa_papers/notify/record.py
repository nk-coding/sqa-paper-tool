"""The durable notification record (ADR 6 §1): one event per review write, fanned out at once.

Producers (``writing/comments.py``, ``suggestions.py``, ``claims.py``, ``review.py``, ``groups.py``) call
:func:`record` next to their ``_ext.publish`` inside the same transaction: if the write commits, its
notifications exist; if it rolls back, there are none.

Recipients are **only regular members** (``project_members`` rows of enabled accounts at record time):
share-link visitors, signed in or not, guests and tokens act but never receive. The actor is never
notified of their own action; an agent token (or the project chat) acts as its user and the event says
``via = 'token'``. Each recipient gets one row with the strongest reason (mention > participant >
watching), kept only when their watch level wants it; ``owner`` (the automatic-archiving notice) ignores
the watch level.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from psycopg.types.json import Jsonb

LEVELS = ("all", "participating", "mentions", "off")
DEFAULT_LEVEL = "participating"
WANTS = {"all": {"mention", "participant", "watching"}, "participating": {"mention", "participant"},
         "mentions": {"mention"}, "off": set()}
SNIPPET_CHARS = 140
BODY_CHARS = 1000


@dataclass(frozen=True)
class Target:
    """What an event is about: ``type`` and ``id`` (the deep link), where (``anchor_id`` → file), the
    review text it carries and, for comments, the comment (its deletion takes the event along)."""

    type: str
    id: str
    anchor_id: str | None = None
    text: str = ""
    comment_id: str | None = None
    detail: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Hint:
    """Who has a stake: ``participants`` and ``mentioned`` (user ids; non-members are dropped),
    ``watchers`` (members on *All activity* hear it too) and ``owner`` (always told, any level)."""

    participants: frozenset = frozenset()
    mentioned: frozenset = frozenset()
    watchers: bool = True
    owner: str | None = None


def _ids(values) -> frozenset:
    return frozenset(str(v) for v in values if v)


def hint(participants=(), mentioned=(), watchers: bool = True, owner: str | None = None) -> Hint:
    return Hint(_ids(participants), _ids(mentioned), watchers, str(owner) if owner else None)


def via_of(who) -> str:
    """``token`` for agent tokens and the project chat (they act as their user), ``guest`` for share-link
    visitors and anonymous callers, ``user`` for members in person, ``system`` without an actor."""
    if who is None:
        return "system"
    if who.token_id or who.origin == "agent":
        return "token"
    return "guest" if who.share_link_id or not who.user_id else "user"


def _actor_label(conn, who) -> str:
    if who is None:
        return ""
    if who.user_id:
        row = conn.execute("SELECT display_name, username FROM users WHERE id = %s",
                           (who.user_id,)).fetchone()
        if row:
            return row["display_name"] or row["username"]
    return (who.guest_name or "").strip()[:120]


def reason_for(user_id: str, h: Hint) -> str | None:
    if h.owner and user_id == h.owner:
        return "owner"
    if user_id in h.mentioned:
        return "mention"
    if user_id in h.participants:
        return "participant"
    return "watching" if h.watchers else None


def recipients(conn, project_id: str, actor_id: str | None, h: Hint) -> dict[str, str]:
    """``{user id: reason}`` of the members who receive the event (the actor never does)."""
    rows = conn.execute("SELECT m.user_id, m.notify_level FROM project_members m "
                        "JOIN users u ON u.id = m.user_id WHERE m.project_id = %s AND NOT u.disabled",
                        (str(project_id),)).fetchall()
    out = {}
    for r in rows:
        uid = str(r["user_id"])
        reason = reason_for(uid, h)
        if uid == actor_id or reason is None:
            continue
        if reason == "owner" or reason in WANTS.get(r["notify_level"], set()):
            out[uid] = reason
    return out


def _place(conn, anchor_id: str | None) -> tuple[str | None, str | None]:
    if not anchor_id:
        return None, None
    row = conn.execute("SELECT a.file_id, f.path FROM anchors a "
                       "LEFT JOIN project_files f ON f.id = a.file_id WHERE a.id = %s",
                       (str(anchor_id),)).fetchone()
    return (str(row["file_id"]) if row and row["file_id"] else None), (row["path"] if row else None)


def record(conn, who, kind: str, project_id: str, target: Target, h: Hint) -> str | None:
    """Record ``kind`` by ``who`` (a ``writing.project.Who``, None for the system) and fan it out; the
    event id, or None when nobody receives it (then nothing is stored)."""
    actor_id = str(who.user_id) if who is not None and who.user_id else None
    to = recipients(conn, project_id, actor_id, h)
    if not to:
        return None
    file_id, path = _place(conn, target.anchor_id)
    text = (target.text or "").strip()
    event = conn.execute(
        "INSERT INTO notification_events (project_id, kind, actor_user_id, actor_label, via, target_type, "
        "target_id, comment_id, file_id, file_path, snippet, body, detail) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (str(project_id), kind, actor_id, _actor_label(conn, who), via_of(who), target.type, str(target.id),
         target.comment_id, file_id, path, text[:SNIPPET_CHARS] or None, text[:BODY_CHARS + 1] or None,
         Jsonb(target.detail))).fetchone()
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO notifications (event_id, user_id, project_id, reason) "
                        "VALUES (%s, %s, %s, %s)",
                        [(event["id"], uid, str(project_id), reason) for uid, reason in to.items()])
    return str(event["id"])
