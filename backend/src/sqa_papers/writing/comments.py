"""Comment threads anchored in project text (commenter role and up; guests via comment and edit links)."""

from __future__ import annotations

from ..access.common import AccessError, jsonable
from ..notify import mentions
from ..notify import record as notify
from . import _ext, anchored
from .project import Who

MAX_BODY = 20000


def _body(text: str) -> str:
    body = (text or "").strip()
    if not body or len(body) > MAX_BODY:
        raise AccessError(f"comment body must be 1..{MAX_BODY} characters", "invalid", 422)
    return body


def _users(conn, ids: set) -> dict[str, dict]:
    ids = {str(i) for i in ids if i}
    if not ids:
        return {}
    rows = conn.execute("SELECT id, display_name FROM users WHERE id = ANY(%s::uuid[])", (list(ids),))
    return {str(r["id"]): {"id": str(r["id"]), "display_name": r["display_name"]} for r in rows}


def list_threads(conn, project_id: str, file_id: str | None = None,
                 resolved: bool | None = None) -> list[dict]:
    sql = ("SELECT t.* FROM comment_threads t JOIN anchors a ON a.id = t.anchor_id "
           "WHERE t.project_id = %s")
    params: list = [str(project_id)]
    if file_id:
        sql += " AND a.file_id = %s"
        params.append(str(file_id))
    if resolved is not None:
        sql += " AND t.resolved_at IS " + ("NOT NULL" if resolved else "NULL")
    threads = conn.execute(sql + " ORDER BY t.created_at", params).fetchall()
    if not threads:
        return []
    comments = conn.execute("SELECT * FROM comments WHERE thread_id = ANY(%s) ORDER BY created_at",
                            ([t["id"] for t in threads],)).fetchall()
    users = _users(conn, {t["created_by"] for t in threads} | {c["author_id"] for c in comments})
    anchors = anchored.as_json(conn, project_id, [str(t["anchor_id"]) for t in threads])
    named = mentions.of_comments(conn, comments)
    by_thread: dict[str, list] = {}
    for c in comments:
        by_thread.setdefault(str(c["thread_id"]), []).append({
            "id": c["id"], "author": users.get(str(c["author_id"])), "guest_name": c["guest_name"],
            "via": "share_link" if c["share_link_id"] else "token" if c.get("token_id") else None,
            "body": c["body"], "created_at": c["created_at"], "edited_at": c["edited_at"],
            "mentions": named.get(str(c["id"]), [])})
    return jsonable([{
        "id": t["id"], "anchor": anchors.get(str(t["anchor_id"])),
        "created_by": users.get(str(t["created_by"])),
        "guest_name": t["guest_name"], "created_at": t["created_at"], "resolved_at": t["resolved_at"],
        "comments": by_thread.get(str(t["id"]), [])} for t in threads])


def get_thread(conn, project_id: str, thread_id: str) -> dict:
    hit = [t for t in list_threads(conn, project_id) if str(t["id"]) == str(thread_id)]
    if not hit:
        raise AccessError("Thread not found", "not_found", 404)
    return hit[0]


def _insert_comment(conn, thread_id: str, who: Who, body: str) -> tuple[str, set[str]]:
    """The new comment's id and the members it mentions (stored, ``notify.mentions``)."""
    row = conn.execute("INSERT INTO comments (thread_id, author_id, share_link_id, guest_name, body, "
                       "token_id) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                       (str(thread_id), who.user_id, who.share_link_id, who.guest_name, _body(body),
                        who.token_id)).fetchone()
    mentioned = mentions.resolve(conn, who.project_id, body)
    mentions.store(conn, str(row["id"]), mentioned)
    return str(row["id"]), mentioned


def _participants(conn, thread_id) -> set[str]:
    """Who has a stake in a thread: its author and everyone who wrote in it."""
    rows = conn.execute("SELECT created_by AS uid FROM comment_threads WHERE id = %(t)s UNION "
                        "SELECT author_id FROM comments WHERE thread_id = %(t)s", {"t": str(thread_id)})
    return {str(r["uid"]) for r in rows if r["uid"]}


def _notify(conn, who: Who, kind: str, thread: dict, *, comment: tuple[str, set[str]] | None = None,
            body: str = "", participants: set[str] | None = None, watchers: bool = True) -> None:
    cid, mentioned = comment or (None, set())
    notify.record(conn, who, kind, who.project_id,
                  notify.Target("thread", str(thread["id"]), str(thread["anchor_id"]), body, cid),
                  notify.hint(participants or (), mentioned, watchers))


def create_thread(conn, who: Who, *, file_id: str, body: str, start: int | None = None,
                  end: int | None = None, rel_start: str | None = None, rel_end: str | None = None) -> dict:
    who.require("commenter")
    _body(body)
    anchor_id = anchored.create(conn, who.project_id, file_id, start, end, rel_start, rel_end)
    row = conn.execute("INSERT INTO comment_threads (project_id, anchor_id, created_by, guest_name, "
                       "token_id, share_link_id) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                       (who.project_id, anchor_id, who.user_id, who.guest_name, who.token_id,
                        who.share_link_id)).fetchone()
    comment = _insert_comment(conn, row["id"], who, body)
    anchored.snapshot_origin(conn, who.project_id)
    _notify(conn, who, "comment.thread", {"id": row["id"], "anchor_id": anchor_id}, comment=comment,
            body=body)
    _changed(conn, who.project_id, row["id"])
    return get_thread(conn, who.project_id, row["id"])


def _thread_row(conn, project_id: str, thread_id: str) -> dict:
    row = conn.execute("SELECT * FROM comment_threads WHERE id = %s AND project_id = %s",
                       (str(thread_id), str(project_id))).fetchone()
    if not row:
        raise AccessError("Thread not found", "not_found", 404)
    return row


def add_comment(conn, who: Who, thread_id: str, body: str) -> dict:
    who.require("commenter")
    thread = _thread_row(conn, who.project_id, thread_id)
    participants = _participants(conn, thread_id)
    comment = _insert_comment(conn, thread_id, who, body)
    _notify(conn, who, "comment.reply", thread, comment=comment, body=body, participants=participants)
    _changed(conn, who.project_id, thread_id)
    return get_thread(conn, who.project_id, thread_id)


def _own_comment(conn, who: Who, comment_id: str, *, owner_may: bool) -> dict:
    row = conn.execute("SELECT c.* FROM comments c JOIN comment_threads t ON t.id = c.thread_id "
                       "WHERE c.id = %s AND t.project_id = %s", (str(comment_id), who.project_id)).fetchone()
    if not row:
        raise AccessError("Comment not found", "not_found", 404)
    mine = (who.user_id and str(row["author_id"]) == who.user_id) or (
        not who.user_id and who.share_link_id and str(row["share_link_id"]) == str(who.share_link_id)
        and row["guest_name"] == who.guest_name)
    if not mine and not (owner_may and who.can("owner")):
        raise AccessError("Only the author may change this comment.", "forbidden", 403)
    return row


def edit_comment(conn, who: Who, comment_id: str, body: str) -> dict:
    who.require("commenter")
    row = _own_comment(conn, who, comment_id, owner_may=False)
    conn.execute("UPDATE comments SET body = %s, edited_at = now() WHERE id = %s", (_body(body), row["id"]))
    added = mentions.store(conn, str(row["id"]), mentions.resolve(conn, who.project_id, body))
    if added:  # only the people the edit newly mentions hear of it
        _notify(conn, who, "comment.mention", _thread_row(conn, who.project_id, row["thread_id"]),
                comment=(str(row["id"]), added), body=body, watchers=False)
    _changed(conn, who.project_id, row["thread_id"])
    return get_thread(conn, who.project_id, row["thread_id"])


def delete_comment(conn, who: Who, comment_id: str) -> None:
    """Delete a comment; a thread without comments goes with it (and its anchor)."""
    who.require("commenter")
    row = _own_comment(conn, who, comment_id, owner_may=True)
    conn.execute("DELETE FROM comments WHERE id = %s", (row["id"],))
    left = conn.execute("SELECT count(*) AS n FROM comments WHERE thread_id = %s",
                        (row["thread_id"],)).fetchone()
    if not left["n"]:
        conn.execute("DELETE FROM anchors WHERE id = (SELECT anchor_id FROM comment_threads WHERE id = %s)",
                     (row["thread_id"],))
    _changed(conn, who.project_id, row["thread_id"])


def reattach(conn, who: Who, thread_id: str, *, file_id: str, start: int | None = None,
             end: int | None = None, rel_start: str | None = None, rel_end: str | None = None) -> dict:
    """Re-attach the thread to a passage a person picked (or confirm its fuzzy position): state ``ok``."""
    who.require("commenter")
    row = _thread_row(conn, who.project_id, thread_id)
    anchored.reattach(conn, who.project_id, str(row["anchor_id"]), file_id, start, end, rel_start, rel_end)
    _changed(conn, who.project_id, thread_id)
    return get_thread(conn, who.project_id, thread_id)


def set_resolved(conn, who: Who, thread_id: str, resolved: bool) -> dict:
    who.require("commenter")
    thread = _thread_row(conn, who.project_id, thread_id)
    via = (who.token_id, who.share_link_id) if resolved else (None, None)  # ADR 3 §9: through what
    conn.execute("UPDATE comment_threads SET resolved_at = " + ("now()" if resolved else "NULL")
                 + ", resolved_by = %s, resolved_token_id = %s, resolved_share_link_id = %s WHERE id = %s",
                 (who.user_id if resolved else None, *via, str(thread_id)))
    if bool(thread["resolved_at"]) != resolved:
        _notify(conn, who, "comment.resolved" if resolved else "comment.reopened", thread,
                participants=_participants(conn, thread_id))
    _changed(conn, who.project_id, thread_id)
    return get_thread(conn, who.project_id, thread_id)


def _changed(conn, project_id: str, thread_id) -> None:
    _ext.publish(conn, project_id, "comments", {"thread_id": str(thread_id)})
