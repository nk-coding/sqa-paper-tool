"""Suggestions: pending edits (from the project agent, the "Suggest edit" form, or a user typing with
track changes on — ``tracked``; revisions and bulk decisions: ``tracked.py``).

Nothing touches the live text until a member with the editor role accepts. Accept applies the
replacement through ``ydocs.service.apply_edits`` with ``expect = {start: original}``: if the text
at the resolved anchor is no longer the text the suggestion was made against (or the anchor is
orphaned), the suggestion turns ``stale`` and accept answers 409.
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

from ..access.common import AccessError, jsonable
from ..notify import record as notify
from . import _ext, anchored, comments
from . import project as P
from .project import Who

MAX_REPLACEMENT = 100_000


def _rationale(row: dict, external: bool) -> str | None:
    """The agent's rationale may quote library papers (it reads them with uncapped internal tools):
    external callers (agent tokens, share-link guests) get None; a person's own rationale stays."""
    return None if external and row["author_kind"] == "agent" else row["rationale"]


def own_of(who) -> str | None:
    """For an agent token (a ``Who`` or a ``Viewer``): its user, whose own token-written suggestions it
    may read back (:func:`_withheld`); None for everyone else."""
    user_id = getattr(who, "user_id", None)
    return str(user_id) if getattr(who, "token_id", None) and user_id else None


def _withheld(row: dict, external: bool, own: str | None = None) -> bool:
    """An agent's replacement reaches external callers (tokens, share-link guests) only once a member
    accepted it (ADR 3 §12): the chat agent reads confidential papers whole, and a token reads their
    excerpts, so a prompt injection could make either write that text into a suggestion. Until then
    they get the anchor and the evidence addresses, not the new text. A token still reads back what
    its own user's tokens proposed (``own``; not chat suggestions): it wrote that text itself."""
    if not external or row["author_kind"] != "agent" or row["status"] == "accepted":
        return False
    return not (own and row.get("chat_id") is None and str(row.get("created_by")) == own)


def _replacement_fields(row: dict, external: bool, own: str | None = None) -> dict:
    if not _withheld(row, external, own):
        return {"replacement": row["replacement"], "evidence": row.get("evidence") or []}
    return {"replacement": None, "replacement_withheld": True,
            "evidence": [{"address": e.get("address")} for e in row.get("evidence") or []]}


def message_text(row: dict) -> str:
    """What notifications carry of a suggestion (ADR 6 §7): its replacement and rationale as an external
    reader may see them, so an agent's text a member has not accepted stays withheld (``_withheld``)."""
    fields = _replacement_fields(row, external=True)
    return "\n\n".join(t for t in (fields["replacement"], _rationale(row, external=True)) if t)


def _notify(conn, who: Who, row: dict, kind: str, participants=()) -> None:
    """Tracked changes are typing (file changes notify nobody); every other suggestion is reported."""
    if row.get("tracked"):
        return
    notify.record(conn, who, kind, who.project_id,
                  notify.Target("suggestion", str(row["id"]), str(row["anchor_id"]), message_text(row)),
                  notify.hint(participants))


def list_suggestions(conn, project_id: str, status: str | None = "pending", *,
                     external: bool = False, own: str | None = None) -> list[dict]:
    """Suggestions with their anchors; ``external``: no agent rationale (see ``_rationale``) and no
    agent replacement before a member accepted it (see ``_withheld``)."""
    sql = "SELECT * FROM suggestions WHERE project_id = %s"
    params: list = [str(project_id)]
    if status:
        sql += " AND status = %s"
        params.append(status)
    rows = conn.execute(sql + " ORDER BY created_at, id", params).fetchall()
    anchors = anchored.as_json(conn, project_id, [str(r["anchor_id"]) for r in rows])
    authors = comments._users(conn, {r["created_by"] for r in rows})
    return [jsonable({
        "id": r["id"], "anchor": anchors.get(str(r["anchor_id"])), "original": r["original"],
        **_replacement_fields(r, external, own), "rationale": _rationale(r, external),
        "author_kind": r["author_kind"], "author": authors.get(str(r["created_by"])),
        "tracked": r.get("tracked", False), "updated_at": r.get("updated_at"),
        "chat_id": r["chat_id"], "turn_id": r["turn_id"], "created_by": r["created_by"],
        "status": r["status"],
        "decided_by": r["decided_by"], "decided_at": r["decided_at"], "created_at": r["created_at"]})
        for r in rows]


def get(conn, project_id: str, suggestion_id: str, *, external: bool = False, own: str | None = None) -> dict:
    hit = [s for s in list_suggestions(conn, project_id, None, external=external, own=own)
           if str(s["id"]) == str(suggestion_id)]
    if not hit:
        raise AccessError("Suggestion not found", "not_found", 404)
    return hit[0]


def create(conn, who: Who, *, file_id: str, replacement: str, rationale: str = "",
           start: int | None = None, end: int | None = None, rel_start: str | None = None,
           rel_end: str | None = None, author_kind: str = "user", chat_id: str | None = None,
           turn_id: str | None = None, evidence: list[dict] | None = None, tracked: bool = False) -> dict:
    """A pending suggestion to replace ``[start, end)`` (empty range = insertion). ``evidence``
    (project agent): ``[{sentence, address}]`` linked as claims on accept (``agent_evidence``).
    ``tracked``: typed in track-changes mode (the editor keeps revising it while its author types)."""
    from . import agent_evidence

    who.require("commenter")
    links = agent_evidence.validate(replacement, evidence)
    if len(replacement or "") > MAX_REPLACEMENT:
        raise AccessError("replacement is too long", "too_large", 413)
    P.require_writable(P.text_file(conn, who.project_id, file_id))
    anchor_id = anchored.create(conn, who.project_id, file_id, start, end, rel_start, rel_end,
                                allow_empty=True)
    original = anchored.resolve(conn, anchor_id).get("quote") or ""
    if original == (replacement or ""):
        conn.execute("DELETE FROM anchors WHERE id = %s", (anchor_id,))
        raise AccessError("the replacement equals the current text", "invalid", 422)
    row = conn.execute(
        "INSERT INTO suggestions (project_id, anchor_id, original, replacement, rationale, author_kind, "
        "chat_id, turn_id, created_by, evidence, tracked, token_id, share_link_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (who.project_id, anchor_id, original, replacement or "", (rationale or "")[:5000],
         "agent" if who.token_id else author_kind,  # a token's suggestion is an agent's on every path
         chat_id, turn_id, who.user_id, Jsonb(links), bool(tracked), who.token_id,
         who.share_link_id)).fetchone()
    _notify(conn, who, _row(conn, who.project_id, row["id"]), "suggestion.created")
    changed(conn, who.project_id, row["id"], "pending")
    return get(conn, who.project_id, row["id"], external=who.is_external, own=own_of(who))


def _row(conn, project_id: str, suggestion_id: str) -> dict:
    row = None
    if P._is_uuid(str(suggestion_id)):
        row = conn.execute("SELECT * FROM suggestions WHERE id = %s AND project_id = %s",
                           (str(suggestion_id), str(project_id))).fetchone()
    if not row:
        raise AccessError("Suggestion not found", "not_found", 404)
    return row


def _pending(conn, project_id: str, suggestion_id: str) -> dict:
    row = _row(conn, project_id, suggestion_id)
    if row["status"] != "pending":
        raise AccessError(f"Suggestion is {row['status']}", "conflict", 409)
    return row


def _decide(conn, who: Who, row: dict, status: str) -> None:
    conn.execute("UPDATE suggestions SET status = %s, decided_by = %s, decided_at = now(), "
                 "decided_token_id = %s, decided_share_link_id = %s WHERE id = %s",
                 (status, who.user_id, who.token_id, who.share_link_id, row["id"]))
    if status in ("accepted", "rejected"):
        _notify(conn, who, {**row, "status": status}, f"suggestion.{status}", [row["created_by"]])
    changed(conn, who.project_id, row["id"], status)


def accept(conn, who: Who, suggestion_id: str) -> str:
    """Apply a pending suggestion → ``accepted`` or ``stale`` (the caller answers 409 for stale).

    The status change is part of the caller's transaction, so a stale mark survives the 409."""
    who.require("editor")
    row = _pending(conn, who.project_id, suggestion_id)
    anchor = anchored.resolve(conn, str(row["anchor_id"]))
    start, end, file_id = anchor.get("start"), anchor.get("end"), anchor.get("file_id")
    original = row["original"] or ""
    if anchor.get("state") == "orphaned" or file_id is None or start is None or end - start != len(original):
        _decide(conn, who, row, "stale")
        return "stale"
    P.require_writable(P.text_file(conn, who.project_id, file_id))
    try:
        _ext.ydocs().apply_edits(conn, str(file_id), [(int(start), int(end), row["replacement"])],
                                 who.actor(), expect={int(start): original})
    except ValueError:
        _decide(conn, who, row, "stale")
        return "stale"
    _decide(conn, who, row, "accepted")
    from . import agent_evidence

    agent_evidence.on_accept(conn, who, row, str(file_id), int(start))  # the agent's own evidence links
    return "accepted"


def reattach(conn, who: Who, suggestion_id: str, *, file_id: str, start: int | None = None,
             end: int | None = None, rel_start: str | None = None, rel_end: str | None = None) -> dict:
    """Re-attach a pending (or stale) suggestion to a passage a person picked: its anchor is ``ok``,
    ``original`` becomes the text there (what accept will expect) and it is pending again."""
    who.require("editor")
    row = _row(conn, who.project_id, suggestion_id)
    if row["status"] not in ("pending", "stale"):
        raise AccessError(f"Suggestion is {row['status']}", "conflict", 409)
    P.require_writable(P.text_file(conn, who.project_id, file_id))
    res = anchored.reattach(conn, who.project_id, str(row["anchor_id"]), file_id, start, end,
                            rel_start, rel_end, allow_empty=True)
    original = res.get("quote") or ""
    if original == row["replacement"]:
        raise AccessError("the replacement equals the text there", "invalid", 422)
    conn.execute("UPDATE suggestions SET original = %s, status = 'pending', decided_by = NULL, "
                 "decided_at = NULL, decided_token_id = NULL, decided_share_link_id = NULL WHERE id = %s",
                 (original, row["id"]))
    changed(conn, who.project_id, row["id"], "pending")
    return get(conn, who.project_id, row["id"], external=who.is_external, own=own_of(who))


def reject(conn, who: Who, suggestion_id: str) -> None:
    who.require("editor")
    _decide(conn, who, _pending(conn, who.project_id, suggestion_id), "rejected")


def changed(conn, project_id: str, suggestion_id, status: str) -> None:
    _ext.publish(conn, project_id, "suggestions", {"suggestion_id": str(suggestion_id), "status": status})
