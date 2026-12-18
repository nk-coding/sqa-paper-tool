"""Paper evidence follows its sentence through a re-analysis of the same file (docs/develop/ingest.md,
"Re-analysing a file").

Item keys are positional (``s:173`` = the 173rd sentence a producer found), and a re-analysis of the
same bytes may segment and number differently (GROBID reachable this time, another Docling). Evidence
keeps the text it was attached to (``claim_evidence.quote``, migration 029), so once the new items are
stored, in the same transaction, every evidence row of the file is matched to them by that text:

==========  ==================================================  ======================================
match       the evidence row afterwards                         its claim
==========  ==================================================  ======================================
same text   the item with that text (its key may differ)        as before: stored review and check
                                                                fingerprints and group sign-offs move
similar     the most similar item; quote and locator updated    ``changed`` since its review
none        ``lost``: key ``lost:<old key>``, pinned to the     ``changed``; the checker answers
            stored quote and locator                            ``cannot_judge`` until re-attached
==========  ==================================================  ======================================

"Same text" compares letters and digits only (producers differ in spacing, hyphenation and quote
marks); "similar" is a ``difflib`` ratio of at least :data:`SIMILAR` or a new item that contains the
whole quote. Each item takes at most one cited sentence; among equal texts the old key wins, then the
nearest page, then reading order. A lost row whose text is found again in a later analysis is current
again. Afterwards no evidence names another sentence: a current row's key names the item with its quote,
a lost key names no item at all. Addresses stored elsewhere follow too: the checker's result of each
claim (its decisive item), and the evidence of open suggestions of the paper's projects, which is linked
when a suggestion is accepted (an address whose sentence is gone becomes ``lost:…``, which accepting
skips). Guards: ``test_reanalysing_a_file_moves_evidence_to_the_same_sentence``,
``test_reanalysis_never_leaves_evidence_pointing_at_another_sentence``.
"""

from __future__ import annotations

import difflib
import unicodedata
from dataclasses import dataclass

from psycopg import sql
from psycopg.types.json import Jsonb

from . import anchored, groups, review
from .evidence import LOST

SIMILAR = 0.9
MIN_CONTAINED = 30  # a quote this short is found inside too many longer sentences


def normalise(text: str | None) -> str:
    """Letters and digits only, NFKC, case-folded."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", text or "").casefold() if ch.isalnum())


def base_key(key: str) -> str:
    """``lost:s:3`` → ``s:3``; ``lost:s:3-2`` → ``s:3`` (a second lost row of one claim)."""
    if not key.startswith(LOST):
        return key
    key = key[len(LOST):]
    head, _, tail = key.rpartition("-")
    return head if head and tail.isdigit() and ":" in head else key


def family(key: str) -> str:
    """The kind an item key names (``s``, ``fig``, ``tab``, ``sec``, ``eq``, ``ref``)."""
    return base_key(key).split(":", 1)[0]


def _page(locator) -> int | None:
    return (locator or {}).get("page") if isinstance(locator, dict) else None


@dataclass(frozen=True)
class Cited:
    """One cited sentence: the key it was stored under, its text and page."""

    key: str
    quote: str
    page: int | None


@dataclass(frozen=True)
class Match:
    key: str
    text: str | None
    locator: dict | None
    exact: bool


# ── matching (pure) ─────────────────────────────────────────────────────────────────────────


def match(cited: list[Cited], items: list[dict]) -> dict[Cited, Match | None]:
    """Each cited sentence → the new item (``{key, text, locator}``, reading order) with its text, or
    None; one item per cited sentence."""
    by_text: dict[tuple[str, str], list[dict]] = {}
    for it in items:
        by_text.setdefault((family(it["key"]), normalise(it["text"])), []).append(it)
    taken: set[str] = set()
    out: dict[Cited, Match | None] = dict.fromkeys(cited)
    for keep_key in (True, False):
        for c in cited:
            if out[c] is None:
                out[c] = _exact(c, by_text, taken, items, keep_key=keep_key)
    for c in cited:
        if out[c] is None:
            out[c] = _similar(c, items, taken)
    return out


def _take(it: dict, taken: set[str], exact: bool) -> Match:
    taken.add(it["key"])
    return Match(it["key"], it.get("text"), it.get("locator"), exact)


def _nearest(c: Cited, candidates: list[dict]) -> dict:
    """The candidate nearest the cited page, the first in reading order among those."""
    return min(enumerate(candidates),
               key=lambda p: (abs((_page(p[1].get("locator")) or 0) - (c.page or 0)), p[0]))[1]


def _exact(c: Cited, by_text: dict, taken: set[str], items: list[dict], *, keep_key: bool) -> Match | None:
    text = normalise(c.quote)
    if not text:  # nothing to compare: only the same key, kind and page count as the same item
        same = [it for it in items if it["key"] == base_key(c.key) and it["key"] not in taken
                and not normalise(it.get("text")) and _page(it.get("locator")) == c.page]
        return _take(same[0], taken, True) if same and keep_key else None
    free = [it for it in by_text.get((family(c.key), text), []) if it["key"] not in taken]
    if keep_key:
        free = [it for it in free if it["key"] == base_key(c.key)]
    return _take(_nearest(c, free), taken, True) if free else None


def _similar(c: Cited, items: list[dict], taken: set[str]) -> Match | None:
    quote = normalise(c.quote)
    if not quote:
        return None
    best, best_score = None, 0.0
    for it in items:
        text = normalise(it.get("text"))
        if not text or it["key"] in taken or family(it["key"]) != family(c.key):
            continue
        contains = len(quote) >= MIN_CONTAINED and quote in text and len(text) <= 2 * len(quote)
        seq = difflib.SequenceMatcher(None, quote, text, autojunk=False)
        if not contains and (seq.real_quick_ratio() < SIMILAR or seq.quick_ratio() < SIMILAR):
            continue
        score = seq.ratio()
        if (contains or score >= SIMILAR) and score > best_score:
            best, best_score = it, score
    return _take(best, taken, False) if best else None


# ── what cites the file ─────────────────────────────────────────────────────────────────────


def _paper(conn, file_id: str) -> dict | None:
    return conn.execute("SELECT p.id, p.ref FROM paper_files f "
                        "JOIN papers p ON p.id = f.paper_id WHERE f.id = %s", (str(file_id),)).fetchone()


def _suggested(conn, paper: dict | None) -> list[dict]:
    """Open suggestions of the paper's project (pending, or stale and re-attachable) whose evidence
    (``[{sentence, address}]``, linked on accept) names an item of the paper."""
    if not paper:
        return []
    rows = conn.execute("SELECT id, evidence FROM suggestions WHERE project_id IN (SELECT project_id FROM "
                        "project_papers WHERE paper_id = %s) AND status IN ('pending', 'stale') "
                        "AND jsonb_array_length(evidence) > 0", (paper["id"],)).fetchall()
    return [r for r in rows if _suggested_keys([r], paper["ref"])]


def _suggested_keys(rows: list[dict], ref: str) -> set[str]:
    prefix = ref + "#"
    addresses = (str((e or {}).get("address") or "") for r in rows for e in r["evidence"] or [])
    keys = (a[len(prefix):] for a in addresses if a.startswith(prefix))
    return {k for k in keys if not k.startswith(LOST)}


def cited(conn, file_id: str) -> dict[str, dict]:
    """Before the file's items are replaced: key → ``{text, locator}`` of the items its evidence rows and
    open suggestions name (the text of an evidence row without a quote of its own, of a suggestion's
    address)."""
    paper = _paper(conn, file_id)
    keys = sorted(_suggested_keys(_suggested(conn, paper), paper["ref"])) if paper else []
    rows = conn.execute("SELECT key, text, locator FROM items WHERE file_id = %(f)s AND (key = ANY(%(k)s) "
                        "OR key IN (SELECT item_key FROM claim_evidence WHERE file_id = %(f)s))",
                        {"f": str(file_id), "k": keys}).fetchall()
    return {r["key"]: r for r in rows}


# ── evidence rows ──────────────────────────────────────────────────────────────────────────


def _unit(row: dict, prior: dict[str, dict]) -> Cited:
    old = (prior.get(row["item_key"]) or {}) if row["state"] == "current" else {}
    quote = row["quote"] if row["quote"] is not None else old.get("text")
    return Cited(row["item_key"], quote or "", _page(row["locator"] or old.get("locator")))


def _suggestion_units(keys: set[str], rows: list[Cited], prior: dict[str, dict]) -> dict[str, Cited]:
    """key → the cited sentence a suggestion's address names: an evidence row's, when one cites the key
    (so both go to the same item), else the old item's."""
    by_key = {u.key: u for u in rows}
    return {k: by_key.get(k) or Cited(k, prior[k]["text"] or "", _page(prior[k]["locator"]))
            for k in keys if k in by_key or k in prior}


def _outcome(row: dict, m: Match | None) -> str:
    if m is None:
        return "still_lost" if row["state"] == "lost" else "lost"
    if row["state"] == "lost":
        return "restored"
    if not m.exact:
        return "similar"
    return "unchanged" if m.key == row["item_key"] else "moved"


def _lost_key(row: dict, used: set[tuple[str, str, str]]) -> str:
    """``lost:<key>``, ``-2``, ``-3`` … when the claim already has a lost row of that key."""
    if row["state"] == "lost":
        return row["item_key"]
    key, n = LOST + row["item_key"], 1
    while (str(row["claim_id"]), str(row["paper_id"]), key) in used:
        n += 1
        key = f"{LOST}{row['item_key']}-{n}"
    return key


def _rewrite(row: dict, unit: Cited, m: Match | None, used: set) -> dict:
    if m is not None:
        return {**row, "item_key": m.key, "quote": m.text, "locator": m.locator, "state": "current"}
    return {**row, "item_key": _lost_key(row, used), "quote": unit.quote or None,
            "locator": row["locator"], "state": "lost"}


def _store(conn, old: list[dict], new: list[dict]) -> None:
    """Replace the changed rows (delete all, then insert: a key may move to one another row held)."""
    for r in old:
        conn.execute("DELETE FROM claim_evidence WHERE claim_id = %s AND paper_id = %s AND item_key = %s",
                     (r["claim_id"], r["paper_id"], r["item_key"]))
    for r in new:
        cols = list(r)
        conn.execute(sql.SQL("INSERT INTO claim_evidence ({}) VALUES ({})").format(
            sql.SQL(", ").join(map(sql.Identifier, cols)), sql.SQL(", ").join(sql.Placeholder() * len(cols))),
            [Jsonb(r[c]) if c == "locator" and r[c] is not None else r[c] for c in cols])


def _remap(conn, rows: list[dict], units: list[Cited], found: dict, project_of: dict[str, str]) -> list[dict]:
    """Rewrite the file's evidence rows; each row's ``{claim_id, project_id, from, to, outcome}``."""
    used = {(str(r["claim_id"]), str(r["paper_id"]), r["item_key"]) for r in rows if r["state"] == "lost"}
    report, old, new = [], [], []
    for r, unit in zip(rows, units, strict=True):
        m = found[unit]
        after = _rewrite(r, unit, m, used)
        used.add((str(r["claim_id"]), str(r["paper_id"]), after["item_key"]))
        if (after["item_key"], after["quote"], after["locator"], after["state"]) != \
                (r["item_key"], r["quote"], r["locator"], r["state"]):
            old.append(r)
            new.append(after)
        report.append({"claim_id": str(r["claim_id"]), "project_id": project_of.get(str(r["claim_id"])),
                       "from": r["item_key"], "to": after["item_key"], "outcome": _outcome(r, m)})
    _store(conn, old, new)
    return report


# ── addresses stored elsewhere: the checker's result, open suggestions ──────────────────────


def _renamed(value, addresses: dict[str, str]):
    """``value`` (JSON) with every address in ``addresses`` replaced, and the ``item_key`` beside it."""
    if isinstance(value, list):
        return [_renamed(v, addresses) for v in value]
    if isinstance(value, str):
        return addresses.get(value, value)
    if not isinstance(value, dict):
        return value
    out = {k: _renamed(v, addresses) for k, v in value.items()}
    if value.get("address") in addresses and "item_key" in out:
        out["item_key"] = out["address"].split("#", 1)[1]
    return out


def _rename_checks(conn, ref: str, report: list[dict]) -> None:
    """The checker's result of a claim names its items: the decisive one is shown by its address, and a
    check that stays current (the claim kept its text) is not run again."""
    by_claim: dict[str, dict[str, str]] = {}
    for r in report:
        if r["from"] != r["to"]:
            by_claim.setdefault(r["claim_id"], {})[f"{ref}#{r['from']}"] = f"{ref}#{r['to']}"
    for cid, addresses in by_claim.items():
        row = conn.execute("SELECT check_result FROM claims WHERE id = %s", (cid,)).fetchone()
        if row and row["check_result"]:
            renamed = _renamed(row["check_result"], addresses)
            if renamed != row["check_result"]:
                conn.execute("UPDATE claims SET check_result = %s WHERE id = %s", (Jsonb(renamed), cid))


def _rename_suggestions(conn, ref: str, suggested: list[dict], units: dict[str, Cited], found: dict) -> None:
    """A suggestion links its evidence when accepted: an address whose sentence is gone becomes a lost
    address, which accepting skips (the sentence then shows as an unsupported statement)."""
    addresses = {f"{ref}#{k}": f"{ref}#{found[u].key}" if found[u] else f"{ref}#{LOST}{k}"
                 for k, u in units.items()}
    for row in suggested:
        renamed = _renamed(row["evidence"], addresses)
        if renamed != row["evidence"]:
            conn.execute("UPDATE suggestions SET evidence = %s WHERE id = %s", (Jsonb(renamed), row["id"]))


# ── claims: fingerprints follow what kept its text ──────────────────────────────────────────


def _claims(conn, project_id: str, rename=None) -> dict[str, dict]:
    """claim id → ``{id, fingerprint, review: {status}, row}`` for every live claim of the project;
    ``rename`` (evidence key → key) gives the fingerprints as other ids would have made them."""
    rows = conn.execute("SELECT * FROM claims WHERE project_id = %s AND deleted_at IS NULL",
                        (str(project_id),)).fetchall()
    anchors = anchored.as_json(conn, project_id, [str(r["anchor_id"]) for r in rows])
    keys = None
    if rename is not None:
        stored = review.evidence_keys(conn, [str(r["id"]) for r in rows])
        keys = {cid: [rename(k) for k in found] for cid, found in stored.items()}
    fps = review.fingerprints(conn, rows, anchors, keys)
    out = {}
    for r in rows:
        cid = str(r["id"])
        orphaned = (anchors.get(str(r["anchor_id"])) or {}).get("state") == "orphaned"
        out[cid] = {"id": cid, "fingerprint": fps[cid], "row": r,
                    "review": {"status": review.status_of(r, fps[cid], orphaned)}}
    return out


def _move_claims(conn, before: dict[str, dict], after: dict[str, dict], kept: set[str]) -> bool:
    moved = False
    for cid in kept & set(before) & set(after):
        old, new = before[cid]["fingerprint"], after[cid]["fingerprint"]
        if old and new and old != new:
            conn.execute(
                "UPDATE claims SET review_fingerprint = CASE WHEN review_fingerprint = %(old)s THEN %(new)s "
                "ELSE review_fingerprint END, check_fingerprint = CASE WHEN check_fingerprint = %(old)s "
                "THEN %(new)s ELSE check_fingerprint END WHERE id = %(id)s",
                {"old": old, "new": new, "id": cid})
            moved = True
    return moved


def _move_groups(conn, project_id: str, before: dict[str, dict], after: dict[str, dict],
                 touched: set[str]) -> None:
    """A signed group whose members all kept their text keeps its sign-off."""
    rows = conn.execute("SELECT * FROM validation_groups WHERE project_id = %s AND signoff_state = 'signed' "
                        "AND deleted_at IS NULL", (str(project_id),)).fetchall()
    for g in rows:
        ids = [cid for cid, c in after.items() if str(c["row"].get("group_id")) == str(g["id"])]
        if touched & set(ids):
            continue
        old = groups.fingerprint(g, [before[cid] for cid in ids if cid in before])
        new = groups.fingerprint(g, [after[cid] for cid in ids])
        if g["signoff_fingerprint"] == old and old != new:
            conn.execute("UPDATE validation_groups SET signoff_fingerprint = %s WHERE id = %s",
                         (new, g["id"]))


def claim_states(conn, project_id: str, rename=None) -> dict[str, dict]:
    """The project's live claims as ``carry_fingerprints`` compares them (``_claims``)."""
    return _claims(conn, project_id, rename)


def carry_fingerprints(conn, project_id: str, before: dict[str, dict]) -> None:
    """Every stored review, check and sign-off fingerprint that matched ``before`` (claim id → state, as
    ``claim_states`` gives it, ``id`` as the group fingerprint names the claim) moves to the claim's
    fingerprint now; an imported project uses this after its ids changed (projects/archive)."""
    if _move_claims(conn, before, _claims(conn, project_id), set(before)):
        _move_groups(conn, project_id, before, _claims(conn, project_id), set())


def _settle_claims(conn, before: dict[str, dict], report: list[dict], claim_ids: set[str]) -> None:
    """Claims that kept their text keep their review, check and sign-off; the others are ``changed`` and
    due for the checker."""
    touched = {r["claim_id"] for r in report if r["outcome"] not in ("unchanged", "moved", "still_lost")}
    for project_id, claims_before in before.items():
        if _move_claims(conn, claims_before, _claims(conn, project_id), claim_ids - touched):
            _move_groups(conn, project_id, claims_before, _claims(conn, project_id), touched)
    for cid in touched:
        conn.execute("UPDATE claims SET updated_at = now() WHERE id = %s", (cid,))
    for project_id in {r["project_id"] for r in report if r["claim_id"] in touched and r["project_id"]}:
        conn.execute("UPDATE projects SET claims_changed_at = now() WHERE id = %s", (project_id,))


OUTCOMES = ("unchanged", "moved", "similar", "restored", "lost", "still_lost")


def follow(conn, file_id: str, prior: dict[str, dict]) -> dict:
    """Match the evidence of ``file_id`` to its new items (call after they are stored, in the same
    transaction; ``prior`` from :func:`cited` before). Returns counts per outcome (:data:`OUTCOMES`) and
    every row's ``{claim_id, project_id, from, to, outcome}``."""
    paper = _paper(conn, file_id)
    rows = conn.execute("SELECT * FROM claim_evidence WHERE file_id = %s "
                        "ORDER BY added_at, claim_id, item_key", (str(file_id),)).fetchall()
    suggested = _suggested(conn, paper)
    report: list[dict] = []
    if paper is not None and (rows or suggested):
        claim_ids = {str(r["claim_id"]) for r in rows}
        project_of = {str(r["id"]): str(r["project_id"]) for r in conn.execute(
            "SELECT id, project_id FROM claims WHERE id = ANY(%s::uuid[])", (sorted(claim_ids),)).fetchall()}
        before = {p: _claims(conn, p) for p in set(project_of.values())}
        items = conn.execute("SELECT key, text, locator FROM items WHERE file_id = %s ORDER BY id",
                             (str(file_id),)).fetchall()
        units = [_unit(r, prior) for r in rows]
        wanted = _suggestion_units(_suggested_keys(suggested, paper["ref"]), units, prior)
        found = match(list(dict.fromkeys([*units, *wanted.values()])), items)
        report = _remap(conn, rows, units, found, project_of)
        _rename_checks(conn, paper["ref"], report)
        _rename_suggestions(conn, paper["ref"], suggested, wanted, found)
        _settle_claims(conn, before, report, claim_ids)
    return {**{k: sum(r["outcome"] == k for r in report) for k in OUTCOMES}, "rows": report}
