"""``.sqa/claims.json``: the project's claims mirrored into its git repository (stream D calls this).

Format (version 1, stable: claims sorted by id, keys sorted, two-space indent, trailing newline)::

    {"version": 1,
     "claims": [{"id": "<uuid>", "kind": "citation" | "free", "cite_keys": [...], "status": "...",
                 "note": "...",
                 "anchor": {"path": "main.tex", "quote": "...", "prefix": "...", "suffix": "...",
                            "pos_hint": 123},
                 "evidence": [{"address": "arxiv:2401.01234#s:12", "note": ""},
                              {"address": "src:eval-py@3f2a9c1b04de#L10-L42", "note": ""}],
                 "group": "RQ1"}],
     "deleted": []}

Import rules (a push that changed the file):

- Claims are upserted by ``id``. A new or unknown id creates a claim; its anchor is found by
  quote in ``anchor.path`` (prefix/suffix, then nearest ``pos_hint``). Claims whose quote is not
  found are skipped. An existing claim is re-anchored only when the pusher changed its anchor entry
  (path, quote or context differ from the sidecar of the commit the push builds on, ``base``) and the
  new quote is found: an entry left as cloned is stale, not an instruction, and must not pull a claim
  off the passage it followed since (a moved passage, a renamed file, a live re-attach).
- ``kind``, ``cite_keys``, ``note`` and the evidence set follow the file; evidence addresses that
  do not name an existing item of an analysed paper of the project are skipped.
- Evidence notes are internal (they may quote paper text, e.g. the project agent's): the export
  leaves them empty, and an empty note in the file keeps the stored one; a non-empty note replaces it.
- ``group`` names the claim's validation group (only present when it has one). A pushed name joins
  the group of that name (case-insensitive), created if missing; ``null`` ungroups the claim; a claim
  without the key keeps its group. Sign-offs never come from a file.
- ``status`` is export-only: verdicts come from verification, never from a pushed file.
- A claim missing from the file is **kept**. Only ids listed in ``deleted`` are deleted.

Confidential papers and sources are exported and imported like open ones (ADR 10: only their PDF and
text stay inside; the sidecar carries addresses). One transition rule: clones made before ADR 10 have
a sidecar without confidential evidence, so an import removes a confidential item only when the base
sidecar (the commit the push builds on) listed it for that claim; without a base it is kept. Source
evidence follows its source's head version, so an exported ``src:`` address may name an older version
on import; it is attached there and follows to the head.
"""

from __future__ import annotations

import json
import logging

from ..access.common import AccessError
from ..sources.address import is_source_address
from . import anchored, claims, evidence, four_eyes, groups, latex, review
from . import project as P

log = logging.getLogger(__name__)

VERSION = 1


def _export_rows(conn, project_id: str) -> list[dict]:
    return conn.execute(
        "SELECT c.id, c.kind, c.cite_keys, c.status, c.note, a.quote, a.prefix, a.suffix, a.pos_hint, "
        "f.path, g.name AS group_name FROM claims c JOIN anchors a ON a.id = c.anchor_id "
        "LEFT JOIN project_files f ON f.id = a.file_id LEFT JOIN validation_groups g ON g.id = c.group_id "
        "WHERE c.project_id = %s AND c.deleted_at IS NULL ORDER BY c.id",
        (str(project_id),)).fetchall()


def export_claims(conn, project_id: str) -> bytes | None:
    """The sidecar for the project's claims; None when the project has no claims."""
    rows = _export_rows(conn, project_id)
    if not rows:
        return None
    ev = evidence.for_claims(conn, [str(r["id"]) for r in rows], with_text=False, with_notes=False)
    out = []
    for r in rows:
        items = sorted(({"address": e["address"], "note": e["note"] or ""} for e in ev.get(str(r["id"]), [])),
                       key=lambda e: e["address"])
        item = {"id": str(r["id"]), "kind": r["kind"], "cite_keys": list(r["cite_keys"] or []),
                "status": r["status"], "note": r["note"] or "", "evidence": items,
                "anchor": {"path": r["path"], "quote": r["quote"], "prefix": r["prefix"] or "",
                           "suffix": r["suffix"] or "", "pos_hint": r["pos_hint"]}}
        if r["group_name"]:
            item["group"] = r["group_name"]
        out.append(item)
    doc = {"version": VERSION, "claims": out, "deleted": []}
    return (json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _locate(conn, project_id: str, anchor: dict) -> tuple[str, int, int] | None:
    try:
        row = P.text_file(conn, project_id, path=str(anchor.get("path") or ""))
    except AccessError:
        return None
    quote = str(anchor.get("quote") or "")
    start = latex.locate_quote(P.read_text(conn, row["id"]), quote, str(anchor.get("prefix") or ""),
                               str(anchor.get("suffix") or ""), anchor.get("pos_hint"))
    return None if start is None else (str(row["id"]), start, start + len(quote))


ANCHOR_KEYS = ("path", "quote", "prefix", "suffix")


def _base_items(data: bytes | str | None) -> dict[str, dict] | None:
    """claim id → its entry in a sidecar (None: no readable sidecar to compare with)."""
    try:
        doc = json.loads(data.decode("utf-8") if isinstance(data, bytes) else data) if data else None
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(doc, dict):
        return None
    return {str(item.get("id")): item for item in doc.get("claims") or [] if isinstance(item, dict)}


def _entry(anchor) -> tuple:
    anchor = anchor if isinstance(anchor, dict) else {}
    return tuple(str(anchor.get(k) or "") for k in ANCHOR_KEYS)


def _pushed_anchor(cid: str, anchor: dict, base: dict[str, dict] | None) -> bool:
    """Did the pusher change this claim's anchor entry (always, without a base to compare with)?"""
    return base is None or cid not in base or _entry(base[cid].get("anchor")) != _entry(anchor)


def _base_addresses(cid: str, base: dict[str, dict] | None) -> set[str]:
    """The evidence addresses the base sidecar listed for a claim (what the pusher was shown)."""
    item = (base or {}).get(cid) or {}
    return {str(e.get("address") or "") for e in item.get("evidence") or [] if isinstance(e, dict)}


def _anchor_moved(conn, claim: dict, anchor: dict) -> bool:
    current = conn.execute(
        "SELECT a.quote, f.path FROM anchors a LEFT JOIN project_files f ON f.id = a.file_id "
        "WHERE a.id = %s", (claim["anchor_id"],)).fetchone()
    return not current or current["quote"] != anchor.get("quote") or current["path"] != anchor.get("path")


def _attach(conn, project_id: str, claim_id: str, item: dict) -> tuple | None:
    """One evidence entry of the file (paper ``ref#key`` or source ``src:…``); its identity, or None
    when it names nothing the pusher may link."""
    addr, note = str(item.get("address") or ""), str(item.get("note") or "")
    try:
        with conn.transaction():
            if is_source_address(addr) or evidence.is_lost_address(addr):
                return evidence.ident(evidence.attach(conn, claim_id, addr, None, note=note,
                                                      keep_note=True, via="git"))
            paper, it = evidence.resolve_item(conn, project_id, addr, None)
            evidence.attach(conn, claim_id, str(paper["id"]), it["key"], note=note, keep_note=True)
            return "paper", str(paper["id"]), it["key"]
    except AccessError as exc:
        log.info("sidecar evidence %s skipped: %s", addr, exc.detail)
        return None


def _sync_evidence(conn, project_id: str, claim_id: str, items: list[dict], shown: set[str]) -> None:
    """Evidence follows the file; a confidential item goes only if the pusher's base listed it
    (``shown``: clones from before ADR 10 never saw it)."""
    wanted = {found for item in items if (found := _attach(conn, project_id, claim_id, item))}
    for e in evidence.for_claims(conn, [claim_id], with_text=False).get(claim_id, []):
        if evidence.ident(e) in wanted or (e.get("confidential") and e["address"] not in shown):
            continue
        evidence.detach_item(conn, claim_id, e)


def _claim_fields(item: dict) -> tuple[str, list[str], str]:
    kind = item.get("kind") if item.get("kind") in claims.KINDS else "free"
    keys = [str(k).strip() for k in item.get("cite_keys") or [] if str(k).strip()]
    return kind, keys if kind == "citation" else [], str(item.get("note") or "")[:5000]


def _new_anchor(conn, project_id: str, anchor: dict) -> str | None:
    spot = _locate(conn, project_id, anchor)
    if spot is None or spot[1] == spot[2]:
        return None
    return anchored.create(conn, project_id, spot[0], spot[1], spot[2])


def _state(conn, cid: str) -> tuple:
    """What a push may change of a claim: kind, cite keys, note, passage and evidence."""
    row = conn.execute("SELECT c.kind, c.cite_keys, c.note, a.quote FROM claims c JOIN anchors a "
                       "ON a.id = c.anchor_id WHERE c.id = %s", (cid,)).fetchone()
    return (dict(row or {}), sorted(review.evidence_keys(conn, [cid]).get(cid, [])))


def _upsert(conn, project_id: str, item: dict, user_id: str | None = None,
            base: dict[str, dict] | None = None) -> str:
    """'updated' | 'created' | 'skipped' for one claim of the file; a claim the push changed is the
    pusher's (its author when created, else its last editor: ``four_eyes``)."""
    outcome = _upsert_row(conn, project_id, item, user_id, base)
    if outcome[0] != "skipped" and (outcome[0] == "created" or outcome[2] != _state(conn, outcome[1])):
        four_eyes.record_edit(conn, outcome[1], user_id, "git")
    return outcome[0]


def _upsert_row(conn, project_id: str, item: dict, user_id: str | None,
                base: dict[str, dict] | None) -> tuple[str, str, tuple | None]:
    """(outcome, claim id, its state before the push)."""
    cid = str(item.get("id") or "")
    existing = None
    if P._is_uuid(cid):
        existing = conn.execute("SELECT * FROM claims WHERE id = %s", (cid,)).fetchone()
    if existing is not None and (str(existing["project_id"]) != str(project_id) or existing["deleted_at"]):
        existing, cid = None, ""  # an id of another project or a deleted claim: never touch it, create afresh
    anchor = item.get("anchor") or {}
    kind, keys, note = _claim_fields(item)
    before = _state(conn, cid) if existing is not None else None
    if existing is not None:
        if (_pushed_anchor(cid, anchor, base) and _anchor_moved(conn, existing, anchor)
                and (new := _new_anchor(conn, project_id, anchor))):
            conn.execute("UPDATE claims SET anchor_id = %s WHERE id = %s", (new, cid))
            conn.execute("DELETE FROM anchors WHERE id = %s", (existing["anchor_id"],))
        conn.execute("UPDATE claims SET kind = %s, cite_keys = %s, note = %s, updated_at = now() "
                     "WHERE id = %s", (kind, keys, note, cid))
        outcome = "updated"
    else:
        anchor_id = _new_anchor(conn, project_id, anchor)
        if anchor_id is None:
            return "skipped", cid, None
        row = conn.execute(
            "INSERT INTO claims (id, project_id, anchor_id, kind, cite_keys, note, created_by, created_via) "
            "VALUES (coalesce(%s::uuid, gen_random_uuid()), %s, %s, %s, %s, %s, %s, 'git') RETURNING id",
            (cid if P._is_uuid(cid) else None, str(project_id), anchor_id, kind, keys, note,
             user_id)).fetchone()
        cid = str(row["id"])
        outcome = "created"
    _sync_evidence(conn, str(project_id), cid, list(item.get("evidence") or []), _base_addresses(cid, base))
    if "group" in item:
        name = item.get("group")
        group_id = groups.ensure_by_name(conn, str(project_id), str(name)) if name else None
        conn.execute("UPDATE claims SET group_id = %s WHERE id = %s", (group_id, cid))
    return outcome, cid, before


def import_claims(conn, project_id: str, data: bytes, *, user_id: str | None = None,
                  base: bytes | None = None) -> dict:
    """Apply a pushed sidecar (rules in the module doc); returns counts (D may ignore them).

    ``base``: the sidecar of the commit the push builds on (None: every anchor entry counts as the
    pusher's, and no confidential evidence is removed)."""
    try:
        doc = json.loads(data.decode("utf-8") if isinstance(data, bytes) else data)
    except (UnicodeDecodeError, ValueError):
        log.warning("project %s: .sqa/claims.json is not valid JSON; ignored", project_id)
        return {"error": "invalid json"}
    if not isinstance(doc, dict):
        return {"error": "not an object"}
    counts = {"created": 0, "updated": 0, "skipped": 0, "deleted": 0}
    entries = _base_items(base)
    for item in doc.get("claims") or []:
        if isinstance(item, dict):
            counts[_upsert(conn, project_id, item, user_id, entries)] += 1
    for cid in doc.get("deleted") or []:
        if P._is_uuid(str(cid)):
            counts["deleted"] += claims.soft_delete(conn, project_id, [str(cid)], None)
    if any(counts[k] for k in ("created", "updated", "deleted")):
        claims.changed(conn, project_id, "*")
    return counts
