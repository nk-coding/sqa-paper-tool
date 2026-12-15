"""Human verification of claims (docs/develop/claim-verification.md).

A claim links a sentence of the manuscript to evidence items. A person checks the link and marks it
``verified`` or ``rejected`` (with a note agents can read to fix it) or resets it to ``unverified``.
The state is shared by the project. With it the claim stores the **fingerprint** of what was
reviewed: the normalised sentence text plus the sorted evidence item keys (for source evidence the
hash of the cited span, so a new source version that changes it shows too). When the current
fingerprint differs (the sentence was rewritten, evidence added or removed), the claim is
``changed`` since its review — derived on every read, never stored. A claim whose sentence was
deleted (anchor orphaned) has no fingerprint and the derived status ``orphaned``: it is not counted
as verified and cannot be reviewed until it is re-attached (its stored state then applies again).

Only people verify: agent tokens, share-link guests and the project chat agent can read the states
and notes but never set them (guard ``test_verify_agents_can_read_but_never_set_verified.py``).
"""

from __future__ import annotations

import hashlib
import json

from ..access.common import AccessError, jsonable
from . import _ext, latex
from .project import Who

STATES = ("unverified", "verified", "rejected")
CHECK_VERDICTS = ("supports", "partly", "does_not_support", "cannot_judge")
DISAGREES = ("partly", "does_not_support")
MAX_NOTE = 5000


def normalise(quote: str) -> str:
    """Sentence text as compared for "changed": comments dropped, whitespace and ties collapsed."""
    text = latex.mask_comments(quote or "").replace("~", " ")
    return " ".join(text.split())


def fingerprint(quote: str, evidence_keys: list[str]) -> str:
    """sha256 over the normalised sentence and the sorted evidence keys (``<paper id>#<item key>``;
    source evidence ``src:<source id>=<span sha256>`` or ``src:<source id>#<selector>=lost``)."""
    body = normalise(quote) + "\n" + "\n".join(sorted(set(evidence_keys)))
    return hashlib.sha256(body.encode()).hexdigest()[:32]


def evidence_keys(conn, claim_ids: list[str]) -> dict[str, list[str]]:
    """claim id → every evidence key, confidential ones included (the fingerprint covers all). Paper
    keys are exactly as before sources existed, so a claim with paper evidence only keeps its
    fingerprint (guard ``test_a_paper_only_claim_keeps_its_fingerprint_after_sources_land.py``)."""
    from ..sources import evidence as source_evidence

    if not claim_ids:
        return {}
    rows = conn.execute("SELECT claim_id, paper_id, item_key FROM claim_evidence "
                        "WHERE claim_id = ANY(%s::uuid[])", (list(claim_ids),)).fetchall()
    out: dict[str, list[str]] = {}
    for r in rows:
        out.setdefault(str(r["claim_id"]), []).append(f"{r['paper_id']}#{r['item_key']}")
    for claim_id, keys in source_evidence.keys(conn, claim_ids).items():
        out.setdefault(claim_id, []).extend(keys)
    return out


def status_of(row: dict, current: str | None, orphaned: bool = False) -> str:
    """``unverified`` | ``verified`` | ``rejected`` | ``changed`` (reviewed, then changed) |
    ``orphaned`` (the sentence is gone: nothing to review until it is re-attached)."""
    if orphaned:
        return "orphaned"
    state = row.get("review_state") or "unverified"
    if state != "unverified" and current and row.get("review_fingerprint") != current:
        return "changed"
    return state


def _people(conn, ids: set) -> dict[str, dict]:
    ids = [str(i) for i in ids if i]
    if not ids:
        return {}
    rows = conn.execute("SELECT id, username, display_name FROM users WHERE id = ANY(%s::uuid[])",
                        (ids,)).fetchall()
    return {str(r["id"]): jsonable(dict(r)) for r in rows}


def _strip_text(res: dict) -> dict:
    """The checker's result without model text over paper text or pixels (rationale, quotes, what the
    vision model said about an image)."""
    out = {k: v for k, v in res.items() if k != "rationale"}
    out["items"] = [{k: v for k, v in i.items() if k != "rationale"} for i in res.get("items") or []]
    if "vision" in out:
        out["vision"] = [{k: v for k, v in i.items() if k not in ("description", "rationale")}
                         for i in out["vision"] or []]
    if out.get("decisive"):
        out["decisive"] = {k: v for k, v in out["decisive"].items() if k != "quote"}
    return out


def _check_view(row: dict, current: str | None, external: bool, visible: set[str],
                text_ok: bool) -> dict | None:
    """The checker's result for a view: members everything; external callers only what concerns
    evidence they see (``visible``), and the rationale and decisive quote only when ``text_ok`` (agent
    tokens on claims without confidential evidence; never guests) and the result is current."""
    res = row.get("check_result")
    if not res:
        return None
    out = {**res, "stale": bool(current and row.get("check_fingerprint") != current),
           "checked_at": row.get("checked_at")}
    if not external:
        return out
    # A stale result may speak about evidence that has gone since (perhaps confidential): no text then.
    out = out if text_ok and not out["stale"] else _strip_text(out)
    out["items"] = [i for i in out.get("items") or [] if i.get("address") in visible]
    if "vision" in out:
        out["vision"] = [i for i in out["vision"] or [] if i.get("address") in visible]
    decisive = out.get("decisive") or {}
    out["decisive"] = decisive if decisive.get("address") in visible else None
    out["added"] = [a for a in res.get("added") or [] if a in visible]
    return out


def decorate(conn, rows: list[dict], out: list[dict], *, external: bool = False, guest: bool = True) -> None:
    """Add ``review`` and ``check`` to the claim dicts ``out`` (same order as the DB ``rows``).

    Agent tokens (``external``, not ``guest``) get the checker's rationale for claims whose evidence
    is all non-confidential (they read those papers whole anyway and must learn why a link fails);
    guests never get it."""
    keys = evidence_keys(conn, [str(r["id"]) for r in rows])
    people = _people(conn, {r.get("reviewed_by") for r in rows})
    for row, claim in zip(rows, out, strict=True):
        anchor = claim.get("anchor") or {}
        orphaned = anchor.get("state") == "orphaned"
        current = None if orphaned else fingerprint(anchor.get("quote") or "", keys.get(str(row["id"]), []))
        evidence = claim.get("evidence") or []
        visible = {e["address"] for e in evidence}
        text_ok = not guest and not any(e.get("confidential") for e in evidence)
        claim["fingerprint"] = current
        claim["created_via"] = row.get("created_via") or "user"
        claim["review"] = jsonable({
            "state": row.get("review_state") or "unverified", "status": status_of(row, current, orphaned),
            "note": row.get("review_note") or "", "by": people.get(str(row.get("reviewed_by"))),
            "at": row.get("reviewed_at"),
            "original": row.get("review_original")})  # a copy's: reviewed in the original, never current
        claim["check"] = jsonable(_check_view(row, current, external, visible, text_ok))


def require_person(who: Who) -> None:
    """Verification is a human judgement: signed-in members in the browser, never tokens, share-link
    visitors (signed in or not, ADR 3 §1) or the project chat agent (``Who.is_person``)."""
    if not who.is_person:
        raise AccessError("Only people verify claims; agents can read the states and notes.",
                          "forbidden", 403)
    who.require("commenter")


def current_fingerprint(conn, project_id: str, claim_row: dict) -> str | None:
    from . import anchored

    anchor = anchored.resolve(conn, str(claim_row["anchor_id"]))
    if anchor.get("state") == "orphaned":
        return None
    return fingerprint(anchor.get("quote") or "", evidence_keys(conn, [str(claim_row["id"])]).get(
        str(claim_row["id"]), []))


def set_review(conn, who: Who, claim_id: str, state: str, note: str | None = None) -> None:
    """Record a person's decision on the claim's current sentence and evidence."""
    from . import claims

    require_person(who)
    if state not in STATES:
        raise AccessError(f"state must be one of {', '.join(STATES)}", "invalid", 422)
    row = claims.claim_row(conn, who.project_id, claim_id)
    fp = current_fingerprint(conn, who.project_id, row) if state != "unverified" else None
    if state != "unverified" and fp is None:
        raise AccessError("The claim's passage is orphaned; re-attach it first.", "conflict", 409)
    text = str(note if note is not None else row.get("review_note") or "").rstrip()[:MAX_NOTE]
    if state == "verified" and note is None:
        text = ""  # a fixed claim's old rejection note is done with
    conn.execute(
        "UPDATE claims SET review_state = %s, review_note = %s, reviewed_by = %s, reviewed_at = now(), "
        "review_fingerprint = %s WHERE id = %s", (state, text, who.user_id, fp, row["id"]))
    seen = sorted(evidence_keys(conn, [str(row["id"])]).get(str(row["id"]), []))
    conn.execute("INSERT INTO claim_review_log (claim_id, state, note, fingerprint, user_id, evidence) "
                 "VALUES (%s, %s, %s, %s, %s, %s::jsonb)",
                 (row["id"], state, text, fp, who.user_id, json.dumps(seen)))
    _ext.publish(conn, who.project_id, "claims", {"claim_id": str(row["id"]), "review": state})


def history(conn, project_id: str, claim_id: str) -> list[dict]:
    from . import claims

    claims.claim_row(conn, project_id, claim_id)
    rows = conn.execute(
        "SELECT l.state, l.note, l.at, u.id AS user_id, u.display_name, u.username FROM claim_review_log l "
        "LEFT JOIN users u ON u.id = l.user_id WHERE l.claim_id = %s ORDER BY l.at DESC, l.id DESC LIMIT 50",
        (str(claim_id),)).fetchall()
    return jsonable([dict(r) for r in rows])
