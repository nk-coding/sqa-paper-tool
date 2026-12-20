"""Passages marked as needing evidence ("needs evidence" marks, docs/develop/claim-verification.md).

A mark exists only because someone set it (decision 2026-12-20): a member from the editor's selection
menu (``POST …/statements``) or an agent (``mark_needs_evidence``), on a passage of a text file, with
an optional note (why, what is missing). Nothing marks text automatically; migration 038 deleted the
statements the server used to record and classify on its own. The table keeps its old name,
``written_statements``; the Verify queue calls its items ``statement`` and its filter ``unsupported``.

A mark is listed in Verify until claims with evidence (paper items or source spans) cover it
(:func:`covered`). Members and agents remove a mark (``DELETE …/statements/{id}``,
``remove_needs_evidence``): the mark and its anchor go, the text stays.
"""

from __future__ import annotations

from ..access.common import AccessError, jsonable
from . import _ext, anchored, latex
from . import project as P
from .project import Who

MAX_NOTE = 2000
VIA = ("user", "token", "agent")


def _via(who: Who) -> str:
    """Who sets a mark: members in person, agent tokens and the project chat agent; never share-link
    visitors (they cannot remove one either)."""
    if who.origin not in VIA:
        raise AccessError("Only project members and their agents mark passages as needing evidence.",
                          "forbidden", 403)
    who.require("commenter")
    return who.origin


def mark(conn, who: Who, *, file_id: str, start: int | None = None, end: int | None = None,
         rel_start: str | None = None, rel_end: str | None = None, note: str = "") -> dict:
    """Mark a passage as needing evidence. The same passage marked again returns the existing mark
    (``existing``: true) with its note."""
    via = _via(who)
    note = (note or "").strip()
    if len(note) > MAX_NOTE:
        raise AccessError(f"note: at most {MAX_NOTE} characters", "invalid", 422)
    file_id = str(P.text_file(conn, who.project_id, file_id)["id"])
    anchor_id = anchored.create(conn, who.project_id, file_id, start, end, rel_start, rel_end)
    quote = anchored.resolve(conn, anchor_id).get("quote") or ""
    if not quote.strip():
        conn.execute("DELETE FROM anchors WHERE id = %s", (anchor_id,))
        raise AccessError("select the passage that needs evidence", "invalid", 422)
    same = _same_passage(conn, who.project_id, file_id, anchor_id)
    if same:
        conn.execute("DELETE FROM anchors WHERE id = %s", (anchor_id,))
        return {**get(conn, who.project_id, same), "existing": True}
    row = conn.execute("INSERT INTO written_statements (project_id, anchor_id, written_via, token_id, "
                       "user_id, note) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                       (who.project_id, anchor_id, via, who.token_id, who.user_id, note)).fetchone()
    _ext.publish(conn, who.project_id, "claims", {"statement_id": str(row["id"])})
    return {**get(conn, who.project_id, str(row["id"])), "existing": False}


def _same_passage(conn, project_id: str, file_id: str, anchor_id: str) -> str | None:
    """The mark already on exactly the new anchor's range, if any."""
    rows = conn.execute("SELECT w.id, w.anchor_id FROM written_statements w JOIN anchors a ON a.id = "
                        "w.anchor_id WHERE w.project_id = %s AND a.file_id = %s",
                        (project_id, file_id)).fetchall()
    anchors = anchored.as_json(conn, project_id, [anchor_id] + [str(r["anchor_id"]) for r in rows])
    new = anchors.get(str(anchor_id)) or {}
    place = (new.get("start"), new.get("end"))
    for r in rows:
        a = anchors.get(str(r["anchor_id"])) or {}
        if a.get("state") != "orphaned" and (a.get("start"), a.get("end")) == place:
            return str(r["id"])
    return None


_SELECT = ("SELECT w.*, u.display_name AS set_by_name FROM written_statements w "
           "LEFT JOIN users u ON u.id = w.user_id WHERE w.project_id = %s")


def _json(row: dict, anchor: dict) -> dict:
    by = {"id": str(row["user_id"]), "display_name": row["set_by_name"]} if row.get("user_id") else None
    return jsonable({"id": row["id"], "anchor": anchor, "sentence": anchor.get("quote"), "note": row["note"],
                     "written_via": row["written_via"], "set_by": by, "created_at": row["created_at"]})


def get(conn, project_id: str, statement_id: str) -> dict:
    if not P._is_uuid(str(statement_id)):
        raise AccessError("Mark not found", "not_found", 404)
    row = conn.execute(_SELECT + " AND w.id = %s", (str(project_id), str(statement_id))).fetchone()
    if row is None:
        raise AccessError("Mark not found", "not_found", 404)
    anchor = anchored.as_json(conn, project_id, [str(row["anchor_id"])]).get(str(row["anchor_id"])) or {}
    return _json(row, anchor)


def remove(conn, who: Who, statement_id: str) -> None:
    """Remove a mark (members and agents): the mark and its anchor go, the text stays."""
    _via(who)
    if not P._is_uuid(str(statement_id)):
        raise AccessError("Mark not found", "not_found", 404)
    row = conn.execute("DELETE FROM written_statements WHERE id = %s AND project_id = %s RETURNING anchor_id",
                       (str(statement_id), who.project_id)).fetchone()
    if row is None:
        raise AccessError("Mark not found", "not_found", 404)
    conn.execute("DELETE FROM anchors WHERE id = %s", (row["anchor_id"],))
    _ext.publish(conn, who.project_id, "claims", {"statement_id": str(statement_id)})


def covered(claim_ranges: list[tuple[str, int, int]], a: dict) -> bool:
    """Claims with evidence cover the mark: together (their union) at least half of it, and every
    ``\\cite`` in it lies inside one of them (same file)."""
    fid, s, e = str(a.get("file_id")), a.get("start") or 0, a.get("end") or 0
    spans = sorted((max(s, cs), min(e, ce)) for f, cs, ce in claim_ranges
                   if f == fid and min(e, ce) > max(s, cs))
    union, reach = 0, s
    for lo, hi in spans:
        union += max(0, hi - max(lo, reach))
        reach = max(reach, hi)
    if not union or 2 * union < e - s:
        return False
    cites = [c for c in latex.find_cites(a.get("quote") or "") if c["cmd"] != "nocite"]
    return all(any(f == fid and cs <= s + c["start"] and s + c["end"] <= ce for f, cs, ce in claim_ranges)
               for c in cites)


def _evidence_claims(conn, project_id: str) -> list[str]:
    """Anchor ids of the live claims with any evidence (paper items or source spans)."""
    rows = conn.execute("SELECT c.anchor_id FROM claims c WHERE c.project_id = %s AND c.deleted_at IS NULL "
                        "AND (EXISTS (SELECT 1 FROM claim_evidence e WHERE e.claim_id = c.id) OR EXISTS "
                        "(SELECT 1 FROM claim_source_evidence s WHERE s.claim_id = c.id))",
                        (str(project_id),)).fetchall()
    return [str(r["anchor_id"]) for r in rows]


def unsupported(conn, project_id: str) -> list[dict]:
    """The marks no claims with evidence cover yet (marks on deleted text are not listed)."""
    rows = conn.execute(_SELECT + " ORDER BY w.created_at", (str(project_id),)).fetchall()
    if not rows:
        return []
    claim_anchors = _evidence_claims(conn, project_id)
    anchors = anchored.as_json(conn, project_id, [str(r["anchor_id"]) for r in rows] + claim_anchors)
    placed = (anchors.get(aid) for aid in claim_anchors)
    ranges = [(str(a.get("file_id")), a.get("start") or 0, a.get("end") or 0)
              for a in placed if a and a.get("state") != "orphaned"]
    out = []
    for r in rows:
        a = anchors.get(str(r["anchor_id"])) or {}
        if a.get("state") != "orphaned" and not covered(ranges, a):
            out.append(_json(r, a))
    return out
