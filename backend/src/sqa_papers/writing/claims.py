"""Claims: passages of the project linked to evidence items in the project's papers.

``citation`` claims sit on a sentence with ``\\cite`` (``cite_keys`` set); ``free`` claims on any
passage. ``scan`` lists every cite site of the .tex files and the claim that covers it, if any.

Deleting a claim is soft (``deleted_at``, ADR 3 §6): the row, its anchor and its review log stay, every
reader skips it, and only editors delete. The checker's ``status`` is written only by the checker job;
people and agents change kind, cite keys and note.
"""

from __future__ import annotations

from .. import shared_reads
from ..access.common import AccessError, jsonable
from ..notify import record as notify
from . import _ext, anchored, evidence, four_eyes, latex, review
from . import project as P
from .project import Who

STATUSES = ("unchecked", "supported", "partial", "unsupported", "contradicted", "error")
KINDS = ("citation", "free")


def _rows(conn, project_id: str, claim_id: str | None = None, ids: list[str] | None = None) -> list[dict]:
    sql = "SELECT * FROM claims WHERE project_id = %s AND deleted_at IS NULL"
    params: list = [str(project_id)]
    if claim_id is not None:
        sql += " AND id = %s"
        params.append(str(claim_id))
    if ids is not None:
        sql += " AND id = ANY(%s::uuid[])"
        params.append([i for i in map(str, ids) if P._is_uuid(i)])
    return conn.execute(sql + " ORDER BY created_at, id", params).fetchall()


def views(who: Who) -> dict:
    """The claim view of an actor: ``external`` (agent tokens, guests) and ``guest`` (share-link
    guests: no item text of any paper, ADR 10)."""
    return {"external": who.is_external, "guest": who.is_guest}


def list_claims(conn, project_id: str, *, file_id: str | None = None, with_text: bool = True,
                external: bool = False, guest: bool | None = None, ids: list[str] | None = None,
                reveal=None) -> list[dict]:
    """Claims with evidence (all of the project, or only ``ids``; anchors, evidence and review state
    are read in bulk), confidential evidence included in every view (ADR 10), in three views:

    - members (not ``external``): everything;
    - agent tokens (``external``, ``guest=False``): item text of non-confidential papers, of confidential
      ones only what ``reveal`` charges to the token's budget (``access.budget.EvidenceCharger``; without
      it none), no evidence notes (free text by members and the project agent; it may quote any paper);
    - share-link guests (``external``, ``guest`` true or left out — the safe side): no item text of any
      paper (they read no paper content), no evidence notes.
    The legacy ``verdict`` (quotes of the uncapped verify) never goes to external callers; the link
    checker's result follows ``review.decorate``."""
    guest = external if guest is None else (external and guest)
    if guest:
        with_text = False
    if file_id is None and ids is None and reveal is None:  # the whole list
        key = ("claims", str(project_id), with_text, external, guest)
        return shared_reads.read(
            conn, key, lambda: _list(conn, project_id, None, with_text, external, guest, None, None))
    return _list(conn, project_id, file_id, with_text, external, guest, ids, reveal)


def _list(conn, project_id: str, file_id: str | None, with_text: bool, external: bool, guest: bool,
          ids: list[str] | None, reveal) -> list[dict]:
    rows = _rows(conn, project_id, ids=ids)
    anchors = anchored.as_json(conn, project_id, [str(r["anchor_id"]) for r in rows])
    ev = evidence.for_claims(conn, [str(r["id"]) for r in rows], with_text=with_text, with_notes=not external,
                             open_text_only=external, reveal=reveal if external and not guest else None)
    out, kept = [], []
    for r in rows:
        anchor = anchors.get(str(r["anchor_id"]))
        if file_id and str((anchor or {}).get("file_id")) != str(file_id):
            continue
        kept.append(r)
        out.append(jsonable({
            "id": r["id"], "anchor": anchor, "kind": r["kind"], "cite_keys": list(r["cite_keys"] or []),
            "status": r["status"], "verdict": None if external else r["verdict"], "note": r["note"],
            "evidence": ev.get(str(r["id"]), []), "updated_at": r["updated_at"],
            "verified_at": r["verified_at"], "group_id": r.get("group_id")}))
    review.decorate(conn, kept, out, external=external, guest=guest)  # review state + checker verdict
    from . import cited_quotes  # lazy: it builds on this module

    proposals = {} if guest else cited_quotes.proposals_for(conn, [str(r["id"]) for r in kept],
                                                            with_text=not external)
    for c in out:
        c["proposals"] = jsonable(proposals.get(str(c["id"]), []))
    return out


def covering(conn, project_id: str, file_id: str, start: int, end: int) -> str | None:
    """Id of a placed (not orphaned) claim of the file whose passage contains ``[start, end)``."""
    for c in list_claims(conn, project_id, file_id=str(file_id), with_text=False):
        a = c.get("anchor") or {}
        if a.get("state") != "orphaned" and (a.get("start") or 0) <= start and end <= (a.get("end") or 0):
            return str(c["id"])
    return None


def get_claim(conn, project_id: str, claim_id: str, *, external: bool = False,
              guest: bool | None = None) -> dict:
    hit = [c for c in list_claims(conn, project_id, external=external, guest=guest, ids=[str(claim_id)])
           if str(c["id"]) == str(claim_id)]
    if not hit:
        raise AccessError("Claim not found", "not_found", 404)
    return hit[0]


def claim_row(conn, project_id: str, claim_id: str) -> dict:
    rows = _rows(conn, project_id, claim_id) if P._is_uuid(str(claim_id)) else []
    if not rows:
        raise AccessError("Claim not found", "not_found", 404)
    return rows[0]


def _clean_keys(keys) -> list[str]:
    return list(dict.fromkeys(str(k).strip() for k in keys if str(k).strip()))


def _quoted_keys(text: str) -> list[str]:
    return _clean_keys(k for c in latex.find_cites(text) for k in c["keys"])


def _sentence_keys(conn, anchor: dict) -> list[str]:
    """Cite keys of the sentence around a passage that has none of its own: a claim on "… are
    shallow" before the sentence's ``~\\cite{k}.`` cites ``k``, as the claim form proposes
    (``latex.claim_context``, source ``sentence``)."""
    start, end = anchor.get("start"), anchor.get("end")
    if not anchor.get("file_id") or start is None or anchor.get("state") == "orphaned":
        return []
    text = P.read_text(conn, str(anchor["file_id"]))
    start, end = int(start), int(end if end is not None else start)
    if not 0 <= start <= end <= len(text):
        return []
    found = latex.claim_context(text, start, end)
    return list(found["cite_keys"]) if found["source"] == "sentence" else []


def _kind_and_keys(text: str, kind: str | None, given: list[str] | None = None) -> tuple[str, list[str]]:
    """Kind and cite keys of a claim on ``text``; ``given`` keys (the form's) win over the scanned ones."""
    keys = _clean_keys(given) if given else _quoted_keys(text)
    if kind is None:
        kind = "citation" if keys else "free"
    if kind not in KINDS:
        raise AccessError(f"kind must be one of {', '.join(KINDS)}", "invalid", 422)
    return kind, keys if kind == "citation" else []


def create(conn, who: Who, *, file_id: str, start: int | None = None, end: int | None = None,
           rel_start: str | None = None, rel_end: str | None = None, kind: str | None = None,
           evidence_refs: list[dict] | None = None, note: str = "", claim_id: str | None = None,
           cite_keys: list[str] | None = None) -> dict:
    """A claim on a range; cite keys come from the anchored text, else from its sentence (a trailing
    ``~\\cite``), or the caller's ``cite_keys``; evidence is validated."""
    who.require("commenter")
    anchor_id = anchored.create(conn, who.project_id, file_id, start, end, rel_start, rel_end)
    anchor = anchored.resolve(conn, anchor_id)
    quote = anchor.get("quote") or ""
    if not cite_keys and kind != "free" and not _quoted_keys(quote):
        cite_keys = _sentence_keys(conn, anchor)
    kind, keys = _kind_and_keys(quote, kind, cite_keys)
    row = conn.execute(
        "INSERT INTO claims (id, project_id, anchor_id, kind, cite_keys, note, created_by, created_via) "
        "VALUES (coalesce(%s::uuid, gen_random_uuid()), %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (claim_id, who.project_id, anchor_id, kind, keys, (note or "")[:5000], who.user_id,
         evidence.via_of(who))).fetchone()
    for ref in evidence_refs or []:
        evidence.attach(conn, row["id"], ref.get("paper") or "", ref.get("item_key"),
                        note=ref.get("note") or "", user_id=who.user_id, via=evidence.via_of(who))
    anchored.snapshot_origin(conn, who.project_id)
    notify.record(conn, who, "claim.created", who.project_id,
                  notify.Target("claim", str(row["id"]), str(anchor_id), quote), notify.hint())
    changed(conn, who.project_id, row["id"], who)
    return get_claim(conn, who.project_id, row["id"], **views(who))


def update(conn, who: Who, claim_id: str, fields: dict) -> dict:
    who.require("commenter")
    claim_row(conn, who.project_id, claim_id)
    sets, params = [], []
    if fields.get("kind") is not None:
        if fields["kind"] not in KINDS:
            raise AccessError(f"kind must be one of {', '.join(KINDS)}", "invalid", 422)
        sets.append("kind = %s")
        params.append(fields["kind"])
    if fields.get("cite_keys") is not None:
        sets.append("cite_keys = %s")
        params.append([str(k).strip() for k in fields["cite_keys"] if str(k).strip()])
    if fields.get("note") is not None:
        sets.append("note = %s")
        params.append(str(fields["note"])[:5000])
    if sets:
        conn.execute(f"UPDATE claims SET {', '.join(sets)}, updated_at = now() WHERE id = %s",
                     [*params, str(claim_id)])
        changed(conn, who.project_id, claim_id, who)
    return get_claim(conn, who.project_id, claim_id, **views(who))


def delete(conn, who: Who, claim_id: str) -> None:
    """Soft-delete the claim (editors; the review log stays)."""
    who.require("editor")
    row = claim_row(conn, who.project_id, claim_id)
    soft_delete(conn, who.project_id, [str(row["id"])], who.user_id)
    changed(conn, who.project_id, claim_id)


def soft_delete(conn, project_id: str, claim_ids: list[str], user_id: str | None) -> int:
    """Mark claims of the project deleted (they leave their group); the number marked."""
    cur = conn.execute("UPDATE claims SET deleted_at = now(), deleted_by = %s, group_id = NULL "
                       "WHERE project_id = %s AND id = ANY(%s::uuid[]) AND deleted_at IS NULL",
                       (user_id, str(project_id), [c for c in map(str, claim_ids) if P._is_uuid(c)]))
    return cur.rowcount


def reattach(conn, who: Who, claim_id: str, *, file_id: str, start: int | None = None,
             end: int | None = None, rel_start: str | None = None, rel_end: str | None = None) -> dict:
    """Re-attach the claim to a passage a person picked (or confirm its fuzzy position): state ``ok``.

    A citation claim takes the cite keys of the new passage, else of its sentence (if it has any). When
    the anchored text
    changed, the last verdict was about other words: the status returns to ``unchecked``."""
    who.require("editor")
    row = claim_row(conn, who.project_id, claim_id)
    before = conn.execute("SELECT quote FROM anchors WHERE id = %s", (row["anchor_id"],)).fetchone()
    res = anchored.reattach(conn, who.project_id, str(row["anchor_id"]), file_id, start, end,
                            rel_start, rel_end)
    quote = res.get("quote") or ""
    keys = _quoted_keys(quote) or _sentence_keys(conn, anchored.resolve(conn, str(row["anchor_id"])))
    if row["kind"] == "citation" and keys:
        conn.execute("UPDATE claims SET cite_keys = %s WHERE id = %s", (keys, row["id"]))
    if before is None or before["quote"] != quote:
        conn.execute("UPDATE claims SET status = 'unchecked', verdict = NULL, verified_at = NULL "
                     "WHERE id = %s", (row["id"],))
    conn.execute("UPDATE claims SET updated_at = now() WHERE id = %s", (row["id"],))
    changed(conn, who.project_id, claim_id, who)
    return get_claim(conn, who.project_id, claim_id, **views(who))


def context(conn, project_id: str, file_id: str, start: int, end: int) -> dict:
    """``latex.claim_context`` for a range of a project text file (what the claim form defaults to)."""
    row = P.text_file(conn, project_id, file_id)
    text = P.read_text(conn, row["id"])
    if not 0 <= start <= end <= len(text):
        raise AccessError(f"range {start}..{end} is outside the text (0..{len(text)})", "invalid", 422)
    return {"file_id": str(row["id"]), "path": row["path"], **latex.claim_context(text, start, end)}


def add_evidence(conn, who: Who, claim_id: str, paper: str, item_key: str | None, note: str = "") -> dict:
    """Link one item of a project paper or source (confidential ones included, ADR 10)."""
    who.require("commenter")
    claim_row(conn, who.project_id, claim_id)
    added = evidence.attach(conn, claim_id, paper, item_key, note=note, user_id=who.user_id,
                            via=evidence.via_of(who))
    changed(conn, who.project_id, claim_id, who)
    return added


def remove_evidence(conn, who: Who, claim_id: str, paper_id: str, item_key: str) -> None:
    who.require("commenter")
    claim_row(conn, who.project_id, claim_id)
    if not evidence.detach(conn, claim_id, paper_id, item_key):
        raise AccessError("Evidence not found", "not_found", 404)
    changed(conn, who.project_id, claim_id, who)


def remove_evidence_item(conn, who: Who, claim_id: str, address: str) -> dict:
    """Remove the evidence item an address names (paper ``ref#key`` or source ``src:…``/``file:…``,
    any version) from the claim; the item as it was."""
    who.require("commenter")
    claim_row(conn, who.project_id, claim_id)
    items = evidence.for_claims(conn, [str(claim_id)], with_text=False).get(str(claim_id), [])
    hit = evidence.find(items, address)
    if hit is None or not evidence.detach_item(conn, claim_id, hit):
        raise AccessError("This claim has no such evidence", "not_found", 404)
    changed(conn, who.project_id, claim_id, who)
    return hit


def changed(conn, project_id: str, claim_id, who: Who | None = None) -> None:
    """Announce the change and make the project's claims due for the debounced link check; with ``who``
    the change is theirs (the claim's last editor, ``four_eyes.record_edit``)."""
    if who is not None and claim_id != "*":
        four_eyes.record_edit(conn, claim_id, who.user_id, evidence.via_of(who))
    conn.execute("UPDATE projects SET claims_changed_at = now() WHERE id = %s", (str(project_id),))
    _ext.publish(conn, project_id, "claims", {"claim_id": str(claim_id)})


def scan(conn, project_id: str) -> list[dict]:
    """Every ``\\cite`` site of the .tex files with its sentence and the covering claim (if any)."""
    return shared_reads.read(conn, ("scan", str(project_id)), lambda: _scan(conn, project_id))


def _scan(conn, project_id: str) -> list[dict]:
    rows = _rows(conn, project_id)  # where the claims sit is all this needs: no evidence, no review state
    anchors = anchored.as_json(conn, project_id, [str(r["anchor_id"]) for r in rows])
    claims = [{"id": str(r["id"]), "anchor": a} for r in rows if (a := anchors.get(str(r["anchor_id"])))]
    out = []
    for row in P.tex_files(conn, project_id):
        text = P.read_text(conn, row["id"])
        mine = [c for c in claims if str(c["anchor"].get("file_id")) == str(row["id"])
                and c["anchor"].get("state") != "orphaned"]
        for site in latex.cite_sites(text):
            hit = next((c for c in mine if (c["anchor"].get("start") or 0) <= site["cite_start"]
                        and site["cite_end"] <= (c["anchor"].get("end") or 0)), None)
            out.append({"file_id": str(row["id"]), "path": row["path"], "start": site["start"],
                        "end": site["end"], "line": site["line"], "sentence": site["sentence"],
                        "keys": site["keys"], "claim_id": hit["id"] if hit else None})
    return out
