"""Validation groups (ADR 2 §7, docs/develop/claim-verification.md#validation-groups).

Claims join named, ordered groups of their project (``claims.group_id``: at most one group per claim,
``NULL`` = ungrouped). Members with the editor role and agent tokens (``projects:write``) create,
rename, describe, reorder and delete groups and assign claims. Every group has **progress** counts,
computed from the claim list on every read (exact, like the Verify queue's counts), and a person's
**sign-off**: allowed once the group has a claim and every member is ``verified``. The sign-off
stores the group fingerprint (:func:`fingerprint`); when the current one differs — the group was
renamed or re-described, a member joined or left, its sentence or evidence changed, a member was
reviewed again — the sign-off shows ``changed``, derived and never stored. A sign-off names the
fingerprint the person saw (409 when the group moved on since). Deleting a group is soft
(``deleted_at``): its sign-off log stays, its claims become ungrouped. Only people sign off
(``review.require_person`` and the editor role): no agent tool calls :func:`sign_off` or :func:`revoke` (guard
``test_agents_can_group_claims_but_never_sign_off_a_group.py``).
"""

from __future__ import annotations

import hashlib
import json
import re

from ..access.common import AccessError, jsonable
from ..notify import record as notify
from . import _ext, claims, evidence, four_eyes, review
from . import project as P
from .project import Who

MAX_NAME = 200
MAX_DESCRIPTION = 5000
MAX_ASSIGN = 500
SIGNOFF_STATUSES = ("none", "signed", "changed")
COUNT_KEYS = ("total", "unverified", "verified", "rejected", "changed", "orphaned", *review.CHECK_VERDICTS,
              "pending", "unsupported")


# ── derived state ──────────────────────────────────────────────────────────────────────────


def member_line(claim: dict) -> dict:
    """What the group fingerprint covers of one member claim (``claims.list_claims`` shape)."""
    return {"claim": str(claim["id"]), "fingerprint": claim.get("fingerprint"),
            "status": (claim.get("review") or {}).get("status") or "unverified"}


def fingerprint(row: dict, members: list[dict]) -> str:
    """sha256 over the group's name and description (ADR 3 §6) and the sorted lines ``<claim id>
    <claim fingerprint> <claim status>`` of its members (ADR 2 §5).

    An orphaned member has no claim fingerprint (``-``); it cannot be verified anyway."""
    lines = sorted(f"{m['claim']} {m['fingerprint'] or '-'} {m['status']}" for m in map(member_line, members))
    head = json.dumps([row.get("name") or "", row.get("description") or ""], ensure_ascii=False)
    return hashlib.sha256("\n".join([head, *lines]).encode()).hexdigest()[:32]


def verdict_of(claim: dict) -> str:
    """The checker's current verdict, or ``pending`` while none is current."""
    check = claim.get("check") or {}
    return (check.get("verdict") or "pending") if check and not check.get("stale") else "pending"


def progress(members: list[dict]) -> dict:
    """Counts of a set of claims: review status, the checker's current verdict, and ``unsupported``
    (no evidence in the caller's view, or the checker says ``does_not_support``)."""
    out = dict.fromkeys(COUNT_KEYS, 0)
    for c in members:
        verdict = verdict_of(c)
        out["total"] += 1
        out[member_line(c)["status"]] += 1
        out[verdict if verdict in out else "pending"] += 1
        out["unsupported"] += int(not c.get("evidence") or verdict == "does_not_support")
    return out


def signoff_status(row: dict, members: list[dict]) -> str:
    """``none`` | ``signed`` (the members are as they were signed) | ``changed``."""
    if row.get("signoff_state") != "signed":
        return "none"
    return "signed" if row.get("signoff_fingerprint") == fingerprint(row, members) else "changed"


def blocking(members: list[dict]) -> list[dict]:
    """Members that keep the group from a sign-off (every member must be ``verified``)."""
    return [{**member_line(c), "path": (c.get("anchor") or {}).get("path"),
             "sentence": ((c.get("anchor") or {}).get("quote") or "")[:300]}
            for c in members if member_line(c)["status"] != "verified"]


# ── reading ────────────────────────────────────────────────────────────────────────────────


def _rows(conn, project_id: str) -> list[dict]:
    return conn.execute("SELECT * FROM validation_groups WHERE project_id = %s AND deleted_at IS NULL "
                        "ORDER BY position, created_at", (str(project_id),)).fetchall()


def group_row(conn, project_id: str, ref: str) -> dict:
    """A group of the project by id, or by name (case-insensitive: agents may name it)."""
    ref = str(ref or "").strip()
    row = None
    if P._is_uuid(ref):
        row = conn.execute("SELECT * FROM validation_groups WHERE project_id = %s AND id = %s "
                           "AND deleted_at IS NULL", (str(project_id), ref)).fetchone()
    if row is None and ref:
        row = conn.execute("SELECT * FROM validation_groups WHERE project_id = %s "
                           "AND lower(name) = lower(%s) AND deleted_at IS NULL",
                           (str(project_id), ref)).fetchone()
    if row is None:
        raise AccessError(f"Validation group {ref!r} not found", "not_found", 404)
    return row


def members_by_group(claim_list: list[dict]) -> dict[str | None, list[dict]]:
    out: dict[str | None, list[dict]] = {}
    for c in claim_list:
        out.setdefault(str(c["group_id"]) if c.get("group_id") else None, []).append(c)
    return out


def view(row: dict, members: list[dict], people: dict) -> dict:
    """A group as the API shows it: name, place, progress, the derived sign-off and the group
    ``fingerprint`` a sign-off names (it covers every member whatever the caller's view)."""
    return jsonable({
        "id": row["id"], "name": row["name"], "description": row["description"], "position": row["position"],
        "created_via": row["created_via"], "created_at": row["created_at"], "progress": progress(members),
        "signoff": {"status": signoff_status(row, members), "note": row["signoff_note"],
                    "by": people.get(str(row["signed_by"])) if row["signed_by"] else None,
                    "at": row["signed_at"], "self": bool(row.get("signoff_self")) and bool(row["signed_by"]),
                    "rule": row.get("signoff_rule"),
                    "original": row.get("signoff_original")},  # a copy's: signed in the original
        "fingerprint": fingerprint(row, members)})


def list_groups(conn, project_id: str, *, external: bool = False, guest: bool | None = None) -> dict:
    """``{groups: [...], ungrouped: <progress>}``; claims are counted in the caller's claim view
    (``claims.views``), the sign-off status covers every member whatever the view."""
    rows = _rows(conn, project_id)
    # The list the claims page asks for at the same time (texts included), so it is built once for both.
    by_group = members_by_group(claims.list_claims(conn, project_id, external=external, guest=guest))
    people = review._people(conn, {r["signed_by"] for r in rows})
    return {"groups": [view(r, by_group.get(str(r["id"]), []), people) for r in rows],
            "ungrouped": progress(by_group.get(None, []))}


def get_group(conn, project_id: str, ref: str, **claim_view) -> dict:
    row = group_row(conn, project_id, ref)
    listed = list_groups(conn, project_id, **claim_view)["groups"]
    return next(g for g in listed if str(g["id"]) == str(row["id"]))


def log(conn, project_id: str, ref: str) -> list[dict]:
    """Every sign-off and revoke of the group, newest first."""
    row = group_row(conn, project_id, ref)
    rows = conn.execute(
        "SELECT l.state, l.note, l.fingerprint, l.members, l.at, l.self_signoff, l.review_rule, "
        "u.id AS user_id, u.display_name, u.username FROM validation_group_log l "
        "LEFT JOIN users u ON u.id = l.user_id WHERE l.group_id = %s "
        "ORDER BY l.at DESC, l.id DESC LIMIT 100", (row["id"],)).fetchall()
    return jsonable([dict(r) for r in rows])


# ── managing (editor role; people and agent tokens) ───────────────────────────────────────


def _manager(who: Who) -> None:
    """Members with the editor role and agent tokens; share-link guests (signed in or not) only read."""
    if who.is_guest:
        raise AccessError("Share-link guests can read validation groups but not change them.",
                          "forbidden", 403)
    who.require("editor")


def _clean_name(name) -> str:
    text = re.sub(r"\s+", " ", str(name or "")).strip()
    if not text:
        raise AccessError("a validation group needs a name", "invalid", 422)
    if len(text) > MAX_NAME:
        raise AccessError(f"the name is longer than {MAX_NAME} characters", "invalid", 422)
    return text


def _name_free(conn, project_id: str, name: str, but: str | None = None) -> None:
    hit = conn.execute("SELECT id FROM validation_groups WHERE project_id = %s AND lower(name) = lower(%s) "
                       "AND deleted_at IS NULL", (str(project_id), name)).fetchone()
    if hit is not None and str(hit["id"]) != str(but):
        raise AccessError(f"A validation group named {name!r} exists already", "conflict", 409)


def _publish(conn, project_id: str, data: dict) -> None:
    _ext.publish(conn, project_id, "groups", {k: str(v) for k, v in data.items()})


def _claims_event(conn, project_id: str, claim_id) -> None:
    """A member list changed: views of the claim update (no new check: the link is the same)."""
    _ext.publish(conn, project_id, "claims", {"claim_id": str(claim_id)})


def _insert(conn, project_id: str, name: str, description: str, user_id: str | None, via: str) -> dict:
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('validation_groups:' || %s))", (str(project_id),))
    _name_free(conn, project_id, name)
    row = conn.execute(
        "INSERT INTO validation_groups (project_id, name, description, position, created_by, created_via) "
        "VALUES (%s, %s, %s, (SELECT coalesce(max(position), -1) + 1 FROM validation_groups "
        "WHERE project_id = %s AND deleted_at IS NULL), %s, %s) RETURNING *",
        (str(project_id), name, description, str(project_id), user_id, via)).fetchone()
    _publish(conn, project_id, {"group_id": row["id"]})
    return row


def create(conn, who: Who, name: str, description: str = "") -> dict:
    _manager(who)
    row = _insert(conn, who.project_id, _clean_name(name), str(description or "")[:MAX_DESCRIPTION],
                  who.user_id, evidence.via_of(who))
    return get_group(conn, who.project_id, str(row["id"]), **claims.views(who))


def _move(conn, project_id: str, group_id: str, position: int) -> None:
    """Put the group at ``position`` (0-based, clamped) and renumber the others densely."""
    ids = [str(r["id"]) for r in _rows(conn, project_id) if str(r["id"]) != str(group_id)]
    ids.insert(max(0, min(int(position), len(ids))), str(group_id))
    for pos, gid in enumerate(ids):
        conn.execute("UPDATE validation_groups SET position = %s WHERE id = %s AND position <> %s",
                     (pos, gid, pos))


def update(conn, who: Who, ref: str, *, name: str | None = None, description: str | None = None,
           position: int | None = None) -> dict:
    """Rename, describe or move a group (``position``: 0-based place in the project's order)."""
    _manager(who)
    row = group_row(conn, who.project_id, ref)
    if name is not None:
        clean = _clean_name(name)
        _name_free(conn, who.project_id, clean, but=str(row["id"]))
        conn.execute("UPDATE validation_groups SET name = %s WHERE id = %s", (clean, row["id"]))
    if description is not None:
        conn.execute("UPDATE validation_groups SET description = %s WHERE id = %s",
                     (str(description)[:MAX_DESCRIPTION], row["id"]))
    if position is not None:
        _move(conn, who.project_id, str(row["id"]), position)
    _publish(conn, who.project_id, {"group_id": row["id"]})
    return get_group(conn, who.project_id, str(row["id"]), **claims.views(who))


def delete(conn, who: Who, ref: str) -> str:
    """Delete a group (soft: the row and its sign-off log stay, ADR 3 §6); its claims become ungrouped."""
    _manager(who)
    row = group_row(conn, who.project_id, ref)
    conn.execute("UPDATE claims SET group_id = NULL WHERE group_id = %s", (row["id"],))
    conn.execute("UPDATE validation_groups SET deleted_at = now(), deleted_by = %s WHERE id = %s",
                 (who.user_id, row["id"]))
    _move_all(conn, who.project_id)
    _publish(conn, who.project_id, {"group_id": row["id"], "deleted": True})
    _claims_event(conn, who.project_id, "*")
    return str(row["id"])


def _move_all(conn, project_id: str) -> None:
    for pos, r in enumerate(_rows(conn, project_id)):
        if r["position"] != pos:
            conn.execute("UPDATE validation_groups SET position = %s WHERE id = %s", (pos, r["id"]))


def assign(conn, who: Who, claim_ids: list[str], ref: str | None) -> dict:
    """Put claims of the project into one group (``ref`` None or '' = ungroup them)."""
    _manager(who)
    ids = list(dict.fromkeys(str(c).strip() for c in claim_ids or [] if str(c).strip()))
    if not ids:
        raise AccessError("name at least one claim", "invalid", 422)
    if len(ids) > MAX_ASSIGN:
        raise AccessError(f"at most {MAX_ASSIGN} claims at once", "invalid", 422)
    rows = [claims.claim_row(conn, who.project_id, c) for c in ids]  # 404 for a claim of another project
    group_id = str(group_row(conn, who.project_id, ref)["id"]) if ref else None
    conn.execute("UPDATE claims SET group_id = %s WHERE id = ANY(%s::uuid[])",
                 (group_id, [str(r["id"]) for r in rows]))
    for cid in [r["id"] for r in rows] if len(rows) <= 20 else ["*"]:
        _claims_event(conn, who.project_id, cid)
    _publish(conn, who.project_id, {"group_id": group_id or ""})
    return {"group_id": group_id, "claims": [str(r["id"]) for r in rows]}


def ensure_by_name(conn, project_id: str, name: str) -> str | None:
    """The id of the group ``name`` (created if missing): a git push's ``group`` (sidecar)."""
    try:
        clean = _clean_name(name)
    except AccessError:
        return None
    hit = conn.execute("SELECT id FROM validation_groups WHERE project_id = %s AND lower(name) = lower(%s) "
                       "AND deleted_at IS NULL", (str(project_id), clean)).fetchone()
    return str(hit["id"] if hit else _insert(conn, project_id, clean, "", None, "git")["id"])


# ── sign-off (people with the editor role only) ────────────────────────────────────────────


def _members(conn, project_id: str, row: dict) -> list[dict]:
    """Every member claim (the members' view: the sign-off covers all evidence)."""
    return members_by_group(claims.list_claims(conn, project_id, with_text=False)).get(str(row["id"]), [])


def _signer(who: Who) -> None:
    review.require_person(who)  # never agent tokens, guests or the project chat agent
    who.require("editor")


def _log(conn, group_id, state: str, note: str, fp: str | None, members: list[dict], user_id,
         four_eyes_seen: tuple[bool, str | None] = (False, None)) -> None:
    conn.execute("INSERT INTO validation_group_log (group_id, state, note, fingerprint, members, user_id, "
                 "self_signoff, review_rule) VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s)",
                 (group_id, state, note, fp, json.dumps([member_line(m) for m in members]), user_id,
                  *four_eyes_seen))


def _notify(conn, who: Who, row: dict, kind: str, note: str) -> None:
    """A sign-off or its withdrawal reaches the group's creator and everyone who signed it before."""
    signers = conn.execute("SELECT DISTINCT user_id FROM validation_group_log WHERE group_id = %s "
                           "AND state = 'signed'", (row["id"],)).fetchall()
    notify.record(conn, who, kind, who.project_id,
                  notify.Target("group", str(row["id"]), text=note, detail={"name": row["name"]}),
                  notify.hint([row["created_by"], *(s["user_id"] for s in signers)]))


class SignOffBlocked(AccessError):
    """409: the group is empty or has members that are not verified (``blocking`` names them)."""

    def __init__(self, detail: str, blocking_claims: list[dict]):
        super().__init__(detail, "conflict", 409)
        self.blocking = blocking_claims


def sign_off(conn, who: Who, ref: str, note: str = "", seen: str | None = None) -> dict:
    """A person's sign-off: every member verified now; stores the group fingerprint and logs it.
    ``seen``: the group fingerprint the person looked at (409 ``moved`` when it changed since)."""
    _signer(who)
    row = group_row(conn, who.project_id, ref)
    members = _members(conn, who.project_id, row)
    if not members:
        raise SignOffBlocked("The group has no claims to sign off.", [])
    if stop := blocking(members):
        raise SignOffBlocked(f"{len(stop)} claim(s) of the group are not verified.", stop)
    rule, own = four_eyes.check_signoff(conn, who.project_id, members, who.user_id)
    fp, text = fingerprint(row, members), str(note or "").strip()[:review.MAX_NOTE]
    review.require_seen(seen, fp, "group")
    conn.execute("UPDATE validation_groups SET signoff_state = 'signed', signoff_fingerprint = %s, "
                 "signoff_note = %s, signed_by = %s, signed_at = now(), signoff_self = %s, signoff_rule = %s "
                 "WHERE id = %s", (fp, text, who.user_id, own, rule, row["id"]))
    _log(conn, row["id"], "signed", text, fp, members, who.user_id, (own, rule))
    _notify(conn, who, row, "group.signed_off", text)
    _publish(conn, who.project_id, {"group_id": row["id"], "signoff": "signed"})
    return get_group(conn, who.project_id, str(row["id"]))


def revoke(conn, who: Who, ref: str, note: str = "") -> dict:
    """Withdraw the sign-off (logged with the members as they are now)."""
    _signer(who)
    row = group_row(conn, who.project_id, ref)
    members = _members(conn, who.project_id, row)
    text = str(note or "").strip()[:review.MAX_NOTE]
    conn.execute("UPDATE validation_groups SET signoff_state = 'none', signoff_fingerprint = NULL, "
                 "signoff_note = '', signed_by = NULL, signed_at = NULL, signoff_self = false, "
                 "signoff_rule = NULL WHERE id = %s", (row["id"],))
    _log(conn, row["id"], "revoked", text, None, members, who.user_id)
    _notify(conn, who, row, "group.revoked", text)
    _publish(conn, who.project_id, {"group_id": row["id"], "signoff": "none"})
    return get_group(conn, who.project_id, str(row["id"]))
