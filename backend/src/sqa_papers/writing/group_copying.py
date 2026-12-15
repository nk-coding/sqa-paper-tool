"""Validation groups in a project copy (``projects.copying``; ADR 2 §7).

Every group is copied with its name, description, place and sign-off (state, note, who, when), and
each copied claim joins the copy of its group. The group fingerprint names claim ids and claim
fingerprints, which differ in the copy, so a stored sign-off fingerprint would never match there: a
sign-off that is current in the original (:func:`groups.signoff_status` ``signed``) and whose members
were all copied gets the copy's fingerprint, so it reads ``signed``; any other sign-off keeps the
original's fingerprint and reads ``changed`` (a member was left out, or the group had changed
already). The group log is not copied, like the review log.
Guard: tests/test_a_project_copy_keeps_its_validation_groups_and_current_sign_offs.py.
"""

from __future__ import annotations

from . import claims, groups

_COLUMNS = ("name", "description", "position", "signoff_state", "signoff_fingerprint", "signoff_note",
            "signed_by", "signed_at", "created_by", "created_via")


def _insert(conn, dst: str, row: dict) -> str:
    new = conn.execute(
        "INSERT INTO validation_groups (project_id, " + ", ".join(_COLUMNS) + ") VALUES (%s, "
        + ", ".join(["%s"] * len(_COLUMNS)) + ") RETURNING id",
        (dst, *(row[c] for c in _COLUMNS)),
    ).fetchone()
    return str(new["id"])


def _assign(conn, new_group: str, members: list[dict], claim_map: dict[str, str]) -> None:
    copied = [claim_map[str(m["id"])] for m in members if str(m["id"]) in claim_map]
    if copied:
        conn.execute("UPDATE claims SET group_id = %s WHERE id = ANY(%s::uuid[])", (new_group, copied))


def _carries_signoff(row: dict, members: list[dict], claim_map: dict[str, str]) -> bool:
    return (row["signoff_state"] == "signed" and groups.signoff_status(row, members) == "signed"
            and all(str(m["id"]) in claim_map for m in members))


def copy_groups(conn, src: str, dst: str, claim_map: dict[str, str]) -> int:
    """Copy ``src``'s groups into ``dst``; ``claim_map`` maps original claim ids to their copies.
    Returns the number of groups copied."""
    rows = groups._rows(conn, src)
    if not rows:
        return 0
    before = groups.members_by_group(claims.list_claims(conn, src, with_text=False))
    carried: list[str] = []
    for row in rows:
        members = before.get(str(row["id"]), [])
        new_id = _insert(conn, dst, row)
        _assign(conn, new_id, members, claim_map)
        if _carries_signoff(row, members, claim_map):
            carried.append(new_id)
    if carried:
        after = groups.members_by_group(claims.list_claims(conn, dst, with_text=False))
        for new_id in carried:
            members = after.get(new_id, [])
            if members and not groups.blocking(members):
                conn.execute("UPDATE validation_groups SET signoff_fingerprint = %s WHERE id = %s",
                             (groups.fingerprint(members), new_id))
    return len(rows)
