"""Four-eyes: the project's review rule (ADR 3 §5, docs/develop/claim-verification.md#four-eyes).

``projects.review_rule``, set by the owner:

- ``relaxed``: anyone with the role verifies and signs off;
- ``non_author_signoff``: anyone verifies (their own claims marked self-verified); a group is signed
  off only by someone who neither verified nor last edited any of its claims;
- ``strict``: nobody verifies a claim they wrote or last edited; nobody signs off a group in which they
  verified or last edited a claim.

Who wrote and who last edited a claim comes from server-side attribution, never from display names:
the author is ``claims.created_by``; the last editor is ``claims.last_edited_by`` (:func:`record_edit`,
on every change of the claim through the app, an agent token or a git push), and when the passage
differs from what it was at that edit, everyone who wrote to its file since (``ydoc_updates`` and the
aggregated ``file_editors``) counts as a last editor too. An agent token acts as its owner, so a
token's claim is its owner's. Self-verification and self-sign-off are recorded under every rule
(``claims.review_self``, ``validation_groups.signoff_self``) and the validation report marks them.
"""

from __future__ import annotations

import hashlib

from ..access.common import AccessError

RULES = ("relaxed", "non_author_signoff", "strict")
DEFAULT_NEW = "non_author_signoff"


def rule_of(conn, project_id: str) -> str:
    row = conn.execute("SELECT review_rule FROM projects WHERE id = %s", (str(project_id),)).fetchone()
    return (row or {}).get("review_rule") or "relaxed"


def set_rule(conn, project_id: str, rule: str) -> str:
    if rule not in RULES:
        raise AccessError(f"review_rule must be one of {', '.join(RULES)}", "invalid", 422)
    conn.execute("UPDATE projects SET review_rule = %s, updated_at = now() WHERE id = %s",
                 (rule, str(project_id)))
    return rule


def quote_hash(quote: str | None) -> str:
    return hashlib.sha256((quote or "").encode()).hexdigest()


def _current_quote(conn, anchor_id) -> str:
    from . import anchored

    return anchored.resolve(conn, str(anchor_id)).get("quote") or ""


def record_edit(conn, claim_id, user_id: str | None, via: str) -> None:
    """The claim was changed by ``user_id`` (None: an anonymous guest or the system) through ``via``."""
    row = conn.execute("SELECT anchor_id FROM claims WHERE id = %s", (str(claim_id),)).fetchone()
    if row is None:
        return
    conn.execute("UPDATE claims SET last_edited_by = %s, last_edited_via = %s, last_edited_at = now(), "
                 "edited_quote = %s WHERE id = %s",
                 (user_id, via, quote_hash(_current_quote(conn, row["anchor_id"])), str(claim_id)))


def _file_editors_since(conn, file_id, since) -> set[str]:
    rows = conn.execute(
        "SELECT user_id FROM ydoc_updates WHERE file_id = %(f)s AND user_id IS NOT NULL "
        "AND (%(t)s::timestamptz IS NULL OR at > %(t)s) "
        "UNION SELECT user_id FROM file_editors WHERE file_id = %(f)s "
        "AND (%(t)s::timestamptz IS NULL OR last_at > %(t)s)", {"f": str(file_id), "t": since}).fetchall()
    return {str(r["user_id"]) for r in rows}


def editors(conn, row: dict, quote: str | None = None) -> set[str]:
    """User ids that count as the claim's last editors (``row``: the ``claims`` row)."""
    out = {str(row["last_edited_by"])} if row.get("last_edited_by") else set()
    anchor = conn.execute("SELECT file_id FROM anchors WHERE id = %s", (row["anchor_id"],)).fetchone()
    if quote is None:
        quote = _current_quote(conn, row["anchor_id"])
    if anchor and anchor["file_id"] and quote_hash(quote) != row.get("edited_quote"):
        out |= _file_editors_since(conn, anchor["file_id"], row.get("last_edited_at"))
    return out


def is_self_review(conn, row: dict, user_id: str | None, quote: str | None = None) -> bool:
    """The claim's author or a last editor reviews it."""
    if not user_id:
        return False
    return str(row.get("created_by") or "") == str(user_id) or str(user_id) in editors(conn, row, quote)


def check_review(conn, project_id: str, row: dict, user_id: str | None, state: str) -> tuple[str, bool]:
    """``(rule, self)`` for a person's review; ``strict`` refuses verifying one's own claim (403)."""
    rule = rule_of(conn, project_id)
    own = is_self_review(conn, row, user_id)
    if rule == "strict" and own and state == "verified":
        raise AccessError("The project's review rule is strict: you wrote or last edited this claim, so "
                          "someone else verifies it.", "review_rule", 403)
    return rule, own and state == "verified"


def _member_rows(conn, members: list[dict]) -> list[dict]:
    ids = [str(m["id"]) for m in members]
    return conn.execute("SELECT * FROM claims WHERE id = ANY(%s::uuid[])", (ids,)).fetchall() if ids else []


def check_signoff(conn, project_id: str, members: list[dict], user_id: str | None) -> tuple[str, bool]:
    """``(rule, self)`` for a sign-off. Self = the signer wrote, last edited or verified a member claim.
    ``non_author_signoff`` and ``strict`` refuse a signer who verified or last edited one (403)."""
    rule = rule_of(conn, project_id)
    quotes = {str(m["id"]): (m.get("anchor") or {}).get("quote") for m in members}
    verified = edited = authored = False
    for row in _member_rows(conn, members):
        verified |= str(row.get("reviewed_by") or "") == str(user_id)
        authored |= str(row.get("created_by") or "") == str(user_id)
        edited |= str(user_id) in editors(conn, row, quotes.get(str(row["id"])))
    if rule != "relaxed" and (verified or edited):
        raise AccessError(f"The project's review rule is {rule}: you verified or last edited a claim of "
                          "this group, so someone else signs it off.", "review_rule", 403)
    return rule, verified or edited or authored
