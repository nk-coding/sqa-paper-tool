"""Guard, the regression the evidence quote exists for (docs/develop/ingest.md, "Re-analysing a file"): a
re-analysis of the same PDF that segments differently (on the deployment: 1729 items before, 1239 after,
a different key set, once GROBID was reachable) must not leave any evidence row naming a sentence nobody
verified. After it, every row either names the sentence it cited (same text), or names a similar one
and its claim shows ``changed``, or is ``lost`` and names no item at all. Before the fix every row kept
its positional key and most of them silently cited another sentence."""
# ruff: noqa: F811

import hashlib

from db_fixtures import app, temp_db  # noqa: F401
from groups_support import OTHER, link, two_claims, verify
from reanalysis_support import analysis, evidence_rows, items_of, reanalyse, resolves_to, vary
from verify_support import SENTENCE
from writing_fakes import fakes  # noqa: F401

from sqa_papers.writing import evidence_follow as F


def _key_set(file_id) -> tuple[int, str]:
    keys = sorted(r["key"] for r in items_of(file_id))
    return len(keys), hashlib.md5(",".join(keys).encode()).hexdigest()  # noqa: S324 (the canary's query)


def _grobid_run(old: list[str]) -> list[str]:
    """Another segmentation of the same text: front matter found, every fourth sentence dropped, two
    sentences merged into one, spacing changed."""
    kept = [t for n, t in enumerate(old) if n % 4 != 1 or n in (5, 9)]
    merged = kept.index(old[10])
    kept[merged:merged + 2] = [kept[merged] + " " + kept[merged + 1]]
    return ["Front matter one.", "Front matter two."] + [t.replace(" ", "  ", 2) for t in kept]


def _status(s, cid: str) -> str:
    claims = s["member"].get(f"/api/projects/{s['pid']}/claims").json()
    return next(c for c in claims if c["id"] == cid)["review"]["status"]


def test_every_evidence_row_names_its_own_sentence_or_is_flagged(app, fakes, monkeypatch):
    s = two_claims(app, fakes)
    file_id, ref = s["paper"]["current_file_id"], s["paper"]["ref"]
    old = vary(file_id)
    link(s, SENTENCE, *(f"{ref}#s:{n}" for n in (0, 1, 5, 9, 10, 11, 13, 17, 21, 25, 29)))
    link(s, OTHER, *(f"{ref}#s:{n}" for n in (4, 6, 7, 12, 28)))
    verify(s, s["a"], s["b"])
    cited = {(str(r["claim_id"]), r["item_key"]): r["quote"] for r in evidence_rows(file_id)}
    assert len(cited) == 18 and all(cited[k] == resolves_to(file_id, k[1]) for k in cited)
    before = _key_set(file_id)

    new = _grobid_run(old)
    report = reanalyse(monkeypatch, file_id, analysis(new, references=12))["evidence"]

    after = _key_set(file_id)
    assert after[0] != before[0] and after[1] != before[1]  # the canary's shape: other count, other keys
    would_have_moved = sum(F.normalise(resolves_to(file_id, key)) != F.normalise(q)
                           for (_c, key), q in cited.items())
    assert would_have_moved >= 12, "the old behaviour (keys kept) must fail this scenario"

    rows = evidence_rows(file_id)
    assert len(rows) == len(cited) and report["lost"] + report["similar"] >= 1
    survivors = {F.normalise(t) for t in new}
    for row in rows:
        cid = str(row["claim_id"])
        if row["state"] == "lost":  # names no item, pinned to what it cited
            assert resolves_to(file_id, row["item_key"]) is None
            assert row["quote"] == cited[(cid, F.base_key(row["item_key"]))]
            assert _status(s, cid) == "changed"
            continue
        named = resolves_to(file_id, row["item_key"])
        assert F.normalise(named) == F.normalise(row["quote"])  # the row's text is the item's text
        if not any(F.normalise(q) == F.normalise(named) for (c, _k), q in cited.items() if c == cid):
            assert _status(s, cid) == "changed", row  # followed to a similar sentence
    for (cid, _key), quote in cited.items():  # a sentence that survived is cited where it went
        if F.normalise(quote) in survivors:
            assert any(r["state"] == "current" and str(r["claim_id"]) == cid
                       and F.normalise(r["quote"]) == F.normalise(quote) for r in rows), quote[:40]
