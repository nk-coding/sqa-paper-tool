"""What changed since a claim's review (status ``changed``): its text, its evidence, or both.

A review binds to the claim's fingerprint (``review.fingerprint``: passage, enclosing sentence and
evidence keys). When that moves on, the claim is ``changed`` and no longer counts as verified. To say
why, the review log row the review wrote (``claim_review_log.evidence``: the evidence keys the person
saw) is compared with now:

- ``text``: the fingerprint over today's passage and sentence with the *reviewed* evidence keys differs
  from the reviewed fingerprint;
- ``evidence``: the items added, removed, or cited in a new version (a new PDF of the paper, a changed
  source span) since, each ``{address, change}`` with ``change`` ``added`` | ``removed`` |
  ``new_version``.

An evidence-only change can be re-confirmed in one step (the review keeps its state and note, on the new
fingerprint). Reviews written before the log kept evidence keys say ``text: null, evidence: null``
(unknown).
"""

from __future__ import annotations

from collections import Counter

from ..access.common import address


def _reviewed_keys(conn, claim_ids: list[str]) -> dict[str, list[str]]:
    """claim id → the evidence keys of the log row its current review wrote (absent: unknown)."""
    rows = conn.execute(
        "SELECT DISTINCT ON (l.claim_id) l.claim_id, l.evidence FROM claim_review_log l "
        "JOIN claims c ON c.id = l.claim_id WHERE l.claim_id = ANY(%s::uuid[]) "
        "AND l.fingerprint = c.review_fingerprint AND l.evidence IS NOT NULL "
        "ORDER BY l.claim_id, l.at DESC, l.id DESC", (list(claim_ids),)).fetchall()
    return {str(r["claim_id"]): [str(k) for k in r["evidence"] or []] for r in rows}


def _split(key: str) -> tuple[str, str]:
    """``<paper id>#<item key>=<sha>`` / ``src:<source id>=<sha>`` → (identity, version)."""
    identity, _, version = key.rpartition("=")
    return identity, version


def evidence_diff(before: list[str], after: list[str]) -> list[tuple[str, str]]:
    """(identity, ``added`` | ``removed`` | ``new_version``) between two lists of evidence keys. A source
    cited by several spans counts each span; a span whose hash differs is a new version of it."""
    old, new = Counter(before), Counter(after)
    gone, came = old - new, new - old
    gone_ids = Counter(_split(k)[0] for k in gone.elements())
    came_ids = Counter(_split(k)[0] for k in came.elements())
    moved = gone_ids & came_ids
    out = [(i, "new_version") for i in sorted(moved.elements())]
    out += [(i, "removed") for i in sorted((gone_ids - moved).elements())]
    out += [(i, "added") for i in sorted((came_ids - moved).elements())]
    return out


def _addresses(conn, identities: set[str]) -> dict[str, str]:
    """identity → the item's address (``<paper ref>#<item key>``, ``src:<source key>[#selector]``)."""
    papers = {i.split("#", 1)[0] for i in identities if not i.startswith("src:")}
    sources = {i[4:].split("#", 1)[0] for i in identities if i.startswith("src:")}
    refs = {str(r["id"]): r["ref"] for r in conn.execute(
        "SELECT id, ref FROM papers WHERE id = ANY(%s::uuid[])", (list(papers),)).fetchall()}
    keys = {str(r["id"]): r["key"] for r in conn.execute(
        "SELECT id, key FROM sources WHERE id = ANY(%s::uuid[])", (list(sources),)).fetchall()}
    out = {}
    for i in identities:
        if i.startswith("src:"):
            sid, _, selector = i[4:].partition("#")
            out[i] = f"src:{keys.get(sid, sid)}" + (f"#{selector}" if selector else "")
        else:
            pid, _, item = i.partition("#")
            out[i] = address(refs[pid], item) if pid in refs else i
    return out


def changes(conn, rows: list[dict], anchors: dict[str, dict]) -> dict[str, dict]:
    """claim id → ``{text, evidence}`` for the reviewed claim ``rows`` whose fingerprint moved (see the
    module doc); ``anchors``: their resolved anchors (API JSON) by anchor id."""
    from . import review

    if not rows:
        return {}
    ids = [str(r["id"]) for r in rows]
    seen = _reviewed_keys(conn, ids)
    now = review.evidence_keys(conn, ids)
    around = review.surroundings(conn, [anchors.get(str(r["anchor_id"])) or {} for r in rows])
    diffs = {i: evidence_diff(seen[i], now.get(i, [])) for i in ids if i in seen}
    names = _addresses(conn, {ident for d in diffs.values() for ident, _c in d})
    out = {}
    for r in rows:
        cid = str(r["id"])
        if cid not in seen:
            out[cid] = {"text": None, "evidence": None}
            continue
        a = anchors.get(str(r["anchor_id"])) or {}
        sentence = (around.get(str(a.get("id"))) or {}).get("sentence") or a.get("quote") or ""
        text_fp = review.fingerprint(a.get("quote") or "", seen[cid], sentence)
        out[cid] = {"text": text_fp != r.get("review_fingerprint"),
                    "evidence": [{"address": names[i], "change": c} for i, c in diffs[cid]]}
    return out
