"""Data step of migration 022 (ADR 3 §6, "Existing verifications"): stored fingerprints move to the
new formula instead of every reviewed claim showing "changed" once.

For every live claim the fingerprint of the old formula (anchored text with comments masked, paper
keys ``<paper id>#<item key>`` without the file hash) is computed from the text as it is now. A stored
``review_fingerprint`` or ``check_fingerprint`` equal to it gets the new fingerprint
(``review.fingerprints``); one that differed already (the claim had changed since its review) keeps its
value and keeps showing "changed". A signed group whose stored fingerprint equals the old group formula
(members only) gets the new group fingerprint (name, description, members). The old formulas are
frozen here; the guard is ``test_existing_verifications_survive_the_fingerprint_change.py``.

Migration 020 (which runs before this step: ``db.run_migrations`` applies every SQL file first) moved
the evidence of every holder but the first of a shared paper to a clone, so its keys name the clone
while the stored fingerprints still name the row it was split from. ``paper_split_clones`` (written by
020) maps each clone back; the old formula is evaluated with the original id, and the table is dropped
at the end: nothing else may link one project's row to another's (ADR 3 §2). Guard:
``test_a_split_paper_keeps_every_holders_verifications_current.py``.
"""

from __future__ import annotations

import hashlib

from sqa_papers.sources import evidence as source_evidence
from sqa_papers.writing import anchored, groups, latex, review


def old_fingerprint(quote: str, keys: list[str]) -> str:
    text = " ".join(latex.mask_comments(quote or "").replace("~", " ").split())
    return hashlib.sha256((text + "\n" + "\n".join(sorted(set(keys)))).encode()).hexdigest()[:32]


def old_group_fingerprint(lines: list[tuple[str, str | None, str]]) -> str:
    body = "\n".join(sorted(f"{claim} {fp or '-'} {status}" for claim, fp, status in lines))
    return hashlib.sha256(body.encode()).hexdigest()[:32]


def split_originals(conn) -> dict[str, str]:
    """clone id → id of the row migration 020 split it from (empty once this step dropped the table)."""
    if conn.execute("SELECT to_regclass('paper_split_clones') AS t").fetchone()["t"] is None:
        return {}
    rows = conn.execute("SELECT clone_id, original_id FROM paper_split_clones").fetchall()
    return {str(r["clone_id"]): str(r["original_id"]) for r in rows}


def _old_keys(conn, claim_ids: list[str], originals: dict[str, str] | None = None) -> dict[str, list[str]]:
    """claim id → evidence keys of the old formula, naming the paper row as it was before 020."""
    originals = originals or {}
    rows = conn.execute("SELECT claim_id, paper_id, item_key FROM claim_evidence "
                        "WHERE claim_id = ANY(%s::uuid[])", (claim_ids,)).fetchall()
    out: dict[str, list[str]] = {}
    for r in rows:
        paper = originals.get(str(r["paper_id"]), str(r["paper_id"]))
        out.setdefault(str(r["claim_id"]), []).append(f"{paper}#{r['item_key']}")
    for claim_id, keys in source_evidence.keys(conn, claim_ids).items():
        out.setdefault(claim_id, []).extend(keys)
    return out


def _claims(conn, project_id: str, originals: dict[str, str]) -> list[dict]:
    """Every live claim with ``old``/``new`` fingerprints and its review status (the same under both:
    a stored fingerprint moves only when it matched)."""
    rows = conn.execute("SELECT * FROM claims WHERE project_id = %s AND deleted_at IS NULL",
                        (project_id,)).fetchall()
    anchors = anchored.as_json(conn, project_id, [str(r["anchor_id"]) for r in rows])
    new = review.fingerprints(conn, rows, anchors)
    keys = _old_keys(conn, [str(r["id"]) for r in rows], originals)
    out = []
    for r in rows:
        a = anchors.get(str(r["anchor_id"])) or {}
        orphaned = a.get("state") == "orphaned"
        old = None if orphaned else old_fingerprint(a.get("quote") or "", keys.get(str(r["id"]), []))
        out.append({**r, "old": old, "new": new[str(r["id"])],
                    "status": review.status_of(r, old, orphaned)})
    return out


def _move_claims(conn, claims: list[dict]) -> None:
    for c in claims:
        if c["old"] is None or c["new"] is None or c["old"] == c["new"]:
            continue
        conn.execute(
            "UPDATE claims SET review_fingerprint = CASE WHEN review_fingerprint = %(old)s THEN %(new)s "
            "ELSE review_fingerprint END, check_fingerprint = CASE WHEN check_fingerprint = %(old)s "
            "THEN %(new)s ELSE check_fingerprint END WHERE id = %(id)s",
            {"old": c["old"], "new": c["new"], "id": c["id"]})


def _move_groups(conn, project_id: str, claims: list[dict]) -> None:
    rows = conn.execute("SELECT * FROM validation_groups WHERE project_id = %s AND signoff_state = 'signed' "
                        "AND deleted_at IS NULL", (project_id,)).fetchall()
    for g in rows:
        members = [c for c in claims if str(c.get("group_id")) == str(g["id"])]
        old = old_group_fingerprint([(str(c["id"]), c["old"], c["status"]) for c in members])
        if g["signoff_fingerprint"] != old:
            continue
        new = groups.fingerprint(g, [{"id": c["id"], "fingerprint": c["new"],
                                      "review": {"status": c["status"]}} for c in members])
        conn.execute("UPDATE validation_groups SET signoff_fingerprint = %s WHERE id = %s", (new, g["id"]))


def run(conn) -> None:
    projects = conn.execute("SELECT DISTINCT project_id FROM claims WHERE deleted_at IS NULL AND "
                            "(review_fingerprint IS NOT NULL OR check_fingerprint IS NOT NULL)").fetchall()
    originals = split_originals(conn)
    for p in projects:
        project_id = str(p["project_id"])
        claims = _claims(conn, project_id, originals)
        _move_claims(conn, claims)
        _move_groups(conn, project_id, claims)
    conn.execute("DROP TABLE IF EXISTS paper_split_clones")
