"""Review of the token's project: comment threads (read, open, reply, edit/delete own, resolve,
re-attach, where a comment or claim was first written) and suggestions — tracked changes included —
(list, propose, revise/withdraw own, accept/reject one or all, re-attach). Passages are named by
``path`` + a ``quote`` that occurs exactly once (offsets are the server's, not the browser's)."""

from __future__ import annotations

from ...writing import anchor_origin, comments, suggestions, tracked
from ..common import AccessError, Viewer
from .common import Result, project, result, text_offset, tool, uuid_arg


def _file_id(conn, who, path: str | None) -> str | None:
    if not path:
        return None
    from ...writing import project as wp

    return str(wp.text_file(conn, who.project_id, path=path)["id"])


@tool("list_comments", "projects:read",
      "Comment threads with their anchored passage (path, quote, state) and comments; `resolved` "
      "false = open (default), true = resolved, null = all; `path` limits to one file.")
def list_comments(conn, viewer: Viewer, resolved: bool | None = False, path: str | None = None) -> Result:
    _row, who = project(conn, viewer)
    threads = comments.list_threads(conn, who.project_id, _file_id(conn, who, path), resolved)
    return result(who, {"threads": threads})


@tool("get_annotation_origin", "projects:read",
      "What a comment thread or claim was first written about: give the `anchor` id (its `anchor.id`; "
      "`anchor.original_quote` holds the original words). Returns the git snapshot of that moment "
      "(sha, time, path) with numbered lines around the passage (first_line, before, passage, after).")
def get_annotation_origin(conn, viewer: Viewer, anchor: str) -> Result:
    _row, who = project(conn, viewer)
    return result(who, {"origin": anchor_origin.find(conn, who.project_id, uuid_arg(anchor, "anchor"))})


@tool("add_comment", "projects:write",
      "Open a comment thread on the passage `quote` (must occur exactly once in `path`).")
def add_comment(conn, viewer: Viewer, path: str, quote: str, body: str) -> Result:
    _row, who = project(conn, viewer, "commenter")
    row, start, end = text_offset(conn, who, path, quote)
    return result(who, {"thread": comments.create_thread(conn, who, file_id=str(row["id"]), body=body,
                                                         start=start, end=end)})


@tool("reply_comment", "projects:write", "Reply to a comment thread.")
def reply_comment(conn, viewer: Viewer, thread: str, body: str) -> Result:
    _row, who = project(conn, viewer, "commenter")
    return result(who, {"thread": comments.add_comment(conn, who, uuid_arg(thread, 'thread'), body)})


@tool("resolve_comment", "projects:write", "Resolve a comment thread (`reopen` = true opens it again).")
def resolve_comment(conn, viewer: Viewer, thread: str, reopen: bool = False) -> Result:
    _row, who = project(conn, viewer, "commenter")
    return result(who, {"thread": comments.set_resolved(conn, who, uuid_arg(thread, 'thread'), not reopen)})


@tool("update_comment", "projects:write",
      "Edit (`body`) or delete (`delete` = true) one of your own comments; a thread without comments goes.")
def update_comment(conn, viewer: Viewer, comment: str, body: str | None = None,
                   delete: bool = False) -> Result:
    _row, who = project(conn, viewer, "commenter")
    comment = uuid_arg(comment, "comment")
    if delete:
        comments.delete_comment(conn, who, comment)
        return result(who, {"deleted": comment})
    if body is None:
        raise AccessError("send body or delete", "invalid", 422)
    return result(who, {"thread": comments.edit_comment(conn, who, comment, body)})


@tool("reattach_comment", "projects:write",
      "Re-attach a thread whose passage was lost (orphaned/fuzzy) to `quote` in `path`.")
def reattach_comment(conn, viewer: Viewer, thread: str, path: str, quote: str) -> Result:
    _row, who = project(conn, viewer, "commenter")
    row, start, end = text_offset(conn, who, path, quote)
    out = comments.reattach(conn, who, uuid_arg(thread, "thread"), file_id=str(row["id"]),
                            start=start, end=end)
    return result(who, {"thread": out})


@tool("list_suggestions", "projects:read",
      "Suggested and tracked changes (original → replacement, anchored passage, author, `tracked` = typed "
      "with track changes on); `status` pending (default), accepted, rejected, stale or '' for all.")
def list_suggestions(conn, viewer: Viewer, status: str = "pending") -> Result:
    _row, who = project(conn, viewer)
    rows = suggestions.list_suggestions(conn, who.project_id, str(status or "") or None,
                                        external=viewer.external,
                                        own=suggestions.own_of(viewer))
    return result(who, {"suggestions": rows})


@tool("propose_edit", "projects:write",
      "Propose replacing the unique `find` in `path` by `replace` as a suggestion for a person to accept "
      "(instead of editing directly).")
def propose_edit(conn, viewer: Viewer, path: str, find: str, replace: str, rationale: str = "") -> Result:
    from ...writing import agent

    _row, who = project(conn, viewer, "commenter")
    return result(who, {"suggestion": agent.propose_edit(conn, who, path, find, replace, rationale)})


@tool("review_suggestion", "projects:write",
      "Accept (applies it to the text) or reject a pending suggestion: `decision` = accept | reject. "
      "A suggestion whose text changed meanwhile becomes stale (conflict).")
def review_suggestion(conn, viewer: Viewer, suggestion: str, decision: str) -> Result:
    _row, who = project(conn, viewer, "editor")
    suggestion = uuid_arg(suggestion, "suggestion")
    if decision == "reject":
        suggestions.reject(conn, who, suggestion)
    elif decision != "accept":
        raise AccessError("decision must be accept or reject", "invalid", 422)
    elif suggestions.accept(conn, who, suggestion) == "stale":
        out = suggestions.get(conn, who.project_id, suggestion, external=viewer.external,
                                        own=suggestions.own_of(viewer))
        return result(who, {"suggestion": out, "stale": True,
                            "hint": "The text changed since the suggestion was made; reattach_suggestion."})
    out = suggestions.get(conn, who.project_id, suggestion, external=viewer.external,
                                        own=suggestions.own_of(viewer))
    return result(who, {"suggestion": out})


@tool("reattach_suggestion", "projects:write",
      "Re-attach a pending or stale suggestion to `quote` in `path` (that text is what it will replace).")
def reattach_suggestion(conn, viewer: Viewer, suggestion: str, path: str, quote: str) -> Result:
    _row, who = project(conn, viewer, "editor")
    row, start, end = text_offset(conn, who, path, quote)
    out = suggestions.reattach(conn, who, uuid_arg(suggestion, "suggestion"), file_id=str(row["id"]),
                               start=start, end=end)
    return result(who, {"suggestion": out})


@tool("revise_suggestion", "projects:write",
      "Revise one of your own pending suggestions: the new `replace` text and, with `path` + `quote` (unique "
      "there), a new passage it replaces. A revision that changes nothing withdraws it.")
def revise_suggestion(conn, viewer: Viewer, suggestion: str, replace: str, path: str | None = None,
                      quote: str | None = None) -> Result:
    _row, who = project(conn, viewer, "commenter")
    where: dict = {}
    if path is not None or quote is not None:
        if not path or quote is None:
            raise AccessError("send path and quote together", "invalid", 422)
        row, start, end = text_offset(conn, who, path, quote)
        where = {"file_id": str(row["id"]), "start": start, "end": end}
    out = tracked.revise(conn, who, uuid_arg(suggestion, "suggestion"), replacement=replace, **where)
    return result(who, {"suggestion": out})


@tool("withdraw_suggestion", "projects:write",
      "Withdraw one of your own pending suggestions (it is deleted).")
def withdraw_suggestion(conn, viewer: Viewer, suggestion: str) -> Result:
    _row, who = project(conn, viewer, "commenter")
    suggestion = uuid_arg(suggestion, "suggestion")
    tracked.withdraw(conn, who, suggestion)
    return result(who, {"withdrawn": suggestion})


@tool("review_all_suggestions", "projects:write",
      "Accept or reject every pending suggestion / tracked change at once (`decision` = accept | reject), "
      "optionally only in `path` and only by `author` (a user id from list_suggestions, or 'agent'). Stale "
      "ones are marked stale and skipped; returns the counts and ids per outcome.")
def review_all_suggestions(conn, viewer: Viewer, decision: str, path: str | None = None,
                           author: str | None = None) -> Result:
    _row, who = project(conn, viewer, "editor")
    out = tracked.decide_all(conn, who, decision, file_id=_file_id(conn, who, path), author=author)
    return result(who, out)
