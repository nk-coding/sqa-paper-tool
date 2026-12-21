"""Claim evidence: items of the project's papers (``<paper ref>#<item key>``), validated on attach.

Evidence always names an existing item of the paper's *current* analysed file and stores that
file (``claim_evidence.file_id``) so the citation carries its PDF version. Only papers of the claim's
project qualify, confidential ones included for every caller (ADR 10). Agent tokens' views get the
text of confidential items only as far as their excerpt budget pays for it (``open_text_only`` with a
``reveal`` that charges, ``access.budget.EvidenceCharger``); share-link guests get no item text.

Evidence notes are internal: members and the project agent write them freely (they may quote
confidential or uncapped paper text), so external views (agent tokens, share-link guests, the git
sidecar ``.sqa/claims.json``) never get them.

Source evidence (``src:<key>@<version>#<selector>``, the ``file:<path>#…`` alias; ADR 2) lives in
``claim_source_evidence`` (:mod:`sqa_papers.sources.evidence`): :func:`attach` sends those addresses
there, and :func:`for_claims` returns the union of both tables — every reader of evidence goes
through it. Items say their ``type`` (``paper`` | ``source``); :func:`ident` and :func:`detach_item`
work on either.

Paper evidence keeps the text and locator of its item (``quote``, ``locator``; migration 029), so a
re-analysis of the file can find the sentence again (:mod:`sqa_papers.writing.evidence_follow`).
Evidence whose sentence is gone from the new analysis is ``lost``: key ``lost:<old key>``, which names no
item, pinned to the stored quote and locator. Only a re-analysis makes a row lost; attaching a lost
address keeps the row that is there (a git push of the exported file names it) and never creates one.
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

from ..access import items
from ..access.common import AccessError, address, jsonable
from ..access.resolve import require_ready
from ..sources import address as source_address
from ..sources import evidence as source_evidence
from . import related

LOST = "lost:"


def split_address(paper: str, item_key: str | None) -> tuple[str, str]:
    """``("arxiv:1#s:3", None)`` or ``("arxiv:1", "s:3")`` → ``("arxiv:1", "s:3")``."""
    paper = str(paper or "").strip()
    key = str(item_key or "").strip()
    if "#" in key:
        paper, key = key.split("#", 1) if not paper else (paper, key.split("#", 1)[1])
    elif not key and "#" in paper:
        paper, key = paper.split("#", 1)
    if not paper or not key:
        raise AccessError("evidence needs a paper and an item key (or an address ref#key)", "invalid", 422)
    return paper, key


def resolve_item(conn, project_id: str, paper_ident: str, item_key: str | None) -> tuple[dict, dict]:
    """(paper, item) for an evidence reference to a paper of the project; other papers look unknown."""
    ident, key = split_address(paper_ident, item_key)
    paper = related.held(conn, project_id, ident)
    if not paper:
        raise AccessError(f"Paper {ident!r} not found", "not_found", 404)
    file_id = require_ready(paper)
    item = items.get_item(conn, file_id, key)
    return paper, {**item, "file_id": file_id}


def _claim_project(conn, claim_id: str) -> str:
    row = conn.execute("SELECT project_id FROM claims WHERE id = %s AND deleted_at IS NULL",
                       (str(claim_id),)).fetchone()
    if row is None:
        raise AccessError("Claim not found", "not_found", 404)
    return str(row["project_id"])


VIA = ("user", "guest", "token", "agent", "checker", "git")


def via_of(who) -> str:
    """``claims.created_via`` / ``claim_evidence.added_via`` of an actor (``Who.origin``)."""
    origin = getattr(who, "origin", "user")
    return origin if origin in VIA else "user"


def attach(conn, claim_id: str, paper_ident: str, item_key: str | None, *, note: str = "",
           user_id: str | None = None, keep_note: bool = False, via: str = "user") -> dict:
    """Attach (or refresh) one evidence item. ``keep_note``: an empty ``note`` keeps the stored one
    (git imports: the exported sidecar never carries notes). ``via``: who linked it (an existing
    item keeps its first attribution). ``src:``/``file:`` addresses attach source evidence."""
    project_id = _claim_project(conn, claim_id)
    joined = source_address.join(paper_ident, item_key)
    if source_address.is_source_address(joined):
        return source_evidence.attach(conn, claim_id, project_id, joined, note=note, user_id=user_id,
                                      via=via if via in VIA else "user", keep_note=keep_note)
    if is_lost_address(joined):
        return _keep_lost(conn, claim_id, project_id, joined, note=note, keep_note=keep_note)
    paper, item = resolve_item(conn, project_id, paper_ident, item_key)
    conn.execute(
        "INSERT INTO claim_evidence (claim_id, paper_id, item_key, file_id, note, added_by, added_via, "
        "quote, locator, state) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'current') "
        "ON CONFLICT (claim_id, paper_id, item_key) DO UPDATE SET file_id = EXCLUDED.file_id, "
        f"quote = EXCLUDED.quote, locator = EXCLUDED.locator, note = {_note_sql(keep_note)}",
        (str(claim_id), paper["id"], item["key"], item["file_id"], (note or "")[:2000], user_id,
         via if via in VIA else "user", item.get("text"),
         Jsonb(item["locator"]) if item.get("locator") else None))
    # A proposal of this passage (found in a cited work, ADR 12 §6) is taken: it goes.
    conn.execute("DELETE FROM evidence_proposals WHERE claim_id = %s AND paper_id = %s AND item_key = %s",
                 (str(claim_id), paper["id"], item["key"]))
    conn.execute("UPDATE claims SET updated_at = now() WHERE id = %s", (str(claim_id),))
    return _attached(paper, item["key"])


def _note_sql(keep_note: bool) -> str:
    return "CASE WHEN EXCLUDED.note = '' THEN claim_evidence.note ELSE EXCLUDED.note END" if keep_note \
        else "EXCLUDED.note"


def _attached(paper: dict, key: str) -> dict:
    return {"type": "paper", "paper_id": str(paper["id"]), "paper_ref": paper["ref"], "item_key": key,
            "address": address(paper["ref"], key)}


def is_lost_address(text: str) -> bool:
    """Whether ``text`` (``<paper ref>#lost:<key>``) names lost paper evidence."""
    return "#" in str(text or "") and str(text).split("#", 1)[1].startswith(LOST)


def _keep_lost(conn, claim_id: str, project_id: str, text: str, *, note: str, keep_note: bool) -> dict:
    """Attaching a lost address keeps the claim's lost row (a note may change); there is nothing to
    create one from, so any other lost address is unknown."""
    ident, key = split_address(text, None)
    paper = related.held(conn, project_id, ident)
    note_sql = "CASE WHEN %(note)s = '' THEN note ELSE %(note)s END" if keep_note else "%(note)s"
    found = paper and conn.execute(
        f"UPDATE claim_evidence SET note = {note_sql} "
        "WHERE claim_id = %(claim)s AND paper_id = %(paper)s AND item_key = %(key)s RETURNING 1",
        {"note": (note or "")[:2000], "claim": str(claim_id), "paper": paper["id"], "key": key}).fetchone()
    if not found:
        raise AccessError(f"{text!r} is not lost evidence of this claim; attach an item of the current "
                          "analysis instead", "not_found", 404)
    return _attached(paper, key)


def ident(item: dict) -> tuple[str, str, str]:
    """The identity of an evidence item (an :func:`attach` answer or a :func:`for_claims` item):
    ``("paper", paper id, item key)`` or ``("source", source id, selector)``."""
    if item.get("type") == "source":
        return "source", str(item["source_id"]), str(item.get("selector") or "")
    return "paper", str(item["paper_id"]), str(item["item_key"])


def detach_item(conn, claim_id: str, item: dict) -> bool:
    """Remove the evidence item ``item`` (paper or source) from the claim."""
    kind, target, key = ident(item)
    if kind == "source":
        return source_evidence.detach(conn, claim_id, target, key)
    return detach(conn, claim_id, target, key)


def find(items: list[dict], text: str) -> dict | None:
    """The evidence item an address names: paper items by their address, source items by source and
    selector (any version; see ``sources.evidence.matches``)."""
    text = str(text or "").strip()
    for previous in (False, True):
        for item in items:
            if item.get("type") == "source" and source_evidence.matches(item, text, previous=previous):
                return item
            if item.get("type") != "source" and not previous and item.get("address") == text:
                return item
    return None


def detach(conn, claim_id: str, paper_id: str, item_key: str) -> bool:
    """Remove one evidence item."""
    cur = conn.execute("DELETE FROM claim_evidence WHERE claim_id = %s AND paper_id = %s AND item_key = %s",
                       (str(claim_id), str(paper_id), item_key))
    conn.execute("UPDATE claims SET updated_at = now() WHERE id = %s", (str(claim_id),))
    return cur.rowcount > 0


def for_claims(conn, claim_ids: list[str], *, with_text: bool = True, with_notes: bool = True,
               open_text_only: bool = False,
               reveal: source_evidence.Reveal | None = None) -> dict[str, list[dict]]:
    """claim id → evidence ``{type: "paper", paper_id, paper_ref, title, item_key, kind, text, locator,
    file_id, note}`` and source evidence (``type: "source"``, see ``sources.evidence``), by time added.

    ``with_text=False`` leaves out the item text (share-link guests get addresses and locators only);
    ``with_notes=False`` blanks the internal notes (external views); ``open_text_only`` (agent tokens)
    gives text only for non-confidential papers, and confidential items' text only when ``reveal``
    charges it (the token's excerpt budget, ADR 10 answer 1; an item that does not fit is marked
    ``text_withheld``). Every item says whether its paper is ``confidential`` in the project."""
    if not claim_ids:
        return {}
    rows = conn.execute(
        "SELECT e.claim_id, e.paper_id, e.item_key, e.file_id, e.note, e.added_via, e.state, p.ref, "
        "p.title, coalesce(pp.confidential, true) AS confidential, i.kind, i.id AS item_id, "
        "coalesce(i.text, e.quote) AS text, coalesce(i.locator, e.locator) AS locator, "
        "f.version AS file_version, e.added_at FROM claim_evidence e "
        "JOIN claims c ON c.id = e.claim_id JOIN papers p ON p.id = e.paper_id "
        "LEFT JOIN project_papers pp ON pp.project_id = c.project_id AND pp.paper_id = e.paper_id "
        "LEFT JOIN paper_files f ON f.id = e.file_id "
        "LEFT JOIN items i ON i.file_id = e.file_id AND i.key = e.item_key "
        "WHERE e.claim_id = ANY(%s::uuid[]) ORDER BY e.added_at, e.item_key", (list(claim_ids),)).fetchall()
    out: dict[str, list[dict]] = {}
    sentences = [r["item_id"] for r in rows if r["kind"] == "sentence"]
    markers = items.citations_of(conn, sentences) if with_text else {}
    for r in rows:
        withheld = open_text_only and r["confidential"]
        ev = {"type": "paper", "paper_id": r["paper_id"], "paper_ref": r["ref"], "title": r["title"],
              "item_key": r["item_key"],
              "address": address(r["ref"], r["item_key"]), "kind": r["kind"], "file_id": r["file_id"],
              "file_version": r["file_version"], "note": r["note"] if with_notes and not withheld else "",
              "added_via": r["added_via"], "confidential": bool(r["confidential"]),
              "locator": r["locator"], "state": r["state"], "added_at": r["added_at"]}
        if with_text:
            source_evidence.with_item_text(ev, r["text"], withheld, reveal)
            if ev.get("text") and r["item_id"] in markers:
                ev["citations"] = markers[r["item_id"]]  # ADR 12 §4: the sentence's markers, on its own text
        out.setdefault(str(r["claim_id"]), []).append(jsonable(ev))
    sources = source_evidence.for_claims(conn, claim_ids, with_text=with_text, with_notes=with_notes,
                                         open_text_only=open_text_only, reveal=reveal)
    for claim_id, found in sources.items():
        out[claim_id] = sorted([*out.get(claim_id, []), *found], key=lambda e: str(e.get("added_at") or ""))
    return out
