"""Reviews, checks and sign-offs survive the new ids (ADR 8 §2).

A claim fingerprint covers its evidence keys, which name paper and source ids, and a group fingerprint
names its claims' ids; all of them are new after an import. The fingerprints the archive's ids gave are
computed again from the imported text with the keys renamed back; every stored fingerprint that equals
one of them moves to the new value, as after a re-analysis that kept the text (``evidence_follow``)."""

from __future__ import annotations

from ...writing import evidence_follow
from .idmap import IdMap, rename


def carry(conn, project_id: str, ids: IdMap) -> int:
    inverse = ids.inverse()
    before = evidence_follow.claim_states(conn, project_id, rename=lambda key: rename(key, inverse))
    if not before:
        return 0
    for cid, state in before.items():
        state["id"] = inverse.get(cid, cid)
    evidence_follow.carry_fingerprints(conn, project_id, before)
    after = evidence_follow.claim_states(conn, project_id)
    pairs = [(cid, s["fingerprint"], after[cid]["fingerprint"]) for cid, s in before.items()
             if cid in after and s["fingerprint"] and after[cid]["fingerprint"]]
    conn.execute(
        "UPDATE claim_review_log l SET fingerprint = v.new FROM unnest(%s::uuid[], %s::text[], %s::text[])"
        " AS v(claim, old, new) WHERE l.claim_id = v.claim AND l.fingerprint = v.old",
        ([p[0] for p in pairs], [p[1] for p in pairs], [p[2] for p in pairs]))
    return len(before)
