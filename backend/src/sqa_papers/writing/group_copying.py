"""Validation groups in a project copy (``projects.copying``; ADR 2 §7, ADR 3 §7).

Every group is copied with its name, description and place, and each copied claim joins the copy of its
group. A sign-off is **not** carried as current: the copy's group starts unsigned and keeps "signed off
in the original by X on D" (``signoff_original``: state, note, who, when, the original project) until
someone signs it off in the copy. The group log is not copied, like the review log.
Guard: tests/test_a_project_copy_keeps_its_validation_groups_and_shows_sign_offs_as_from_the_original.py.
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

from . import claims, groups

_COLUMNS = ("name", "description", "position", "created_by", "created_via")


def _insert(conn, src: str, dst: str, row: dict) -> str:
    from ..projects.copying import original

    kept = None
    if row["signoff_state"] == "signed":
        kept = original(conn, src, "signed", row["signoff_note"], row["signed_by"], row["signed_at"])
    new = conn.execute(
        "INSERT INTO validation_groups (project_id, signoff_original, " + ", ".join(_COLUMNS)
        + ") VALUES (%s, %s, " + ", ".join(["%s"] * len(_COLUMNS)) + ") RETURNING id",
        (dst, Jsonb(kept) if kept else None, *(row[c] for c in _COLUMNS)),
    ).fetchone()
    return str(new["id"])


def _assign(conn, new_group: str, members: list[dict], claim_map: dict[str, str]) -> None:
    copied = [claim_map[str(m["id"])] for m in members if str(m["id"]) in claim_map]
    if copied:
        conn.execute("UPDATE claims SET group_id = %s WHERE id = ANY(%s::uuid[])", (new_group, copied))


def copy_groups(conn, src: str, dst: str, claim_map: dict[str, str]) -> int:
    """Copy ``src``'s groups into ``dst``; ``claim_map`` maps original claim ids to their copies.
    Returns the number of groups copied."""
    rows = groups._rows(conn, src)
    if not rows:
        return 0
    before = groups.members_by_group(claims.list_claims(conn, src, with_text=False))
    for row in rows:
        _assign(conn, _insert(conn, src, dst, row), before.get(str(row["id"]), []), claim_map)
    return len(rows)
