"""Guard (docs/develop/ingest.md, "Re-analysing a file"): when a re-analysis of the same file numbers the
sentences differently, each evidence row moves to the new key of the sentence it cited. A claim whose
evidence kept its text stays as reviewed: its review and check fingerprints and its group's sign-off move
along, so nobody has to verify the same sentence again, and the addresses the checker's result and an
open suggestion's evidence name move with them. Spacing, hyphenation and quote marks do not
count as a different text; among repeated texts the old key, then the nearest page, wins."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from groups_support import assign, group, make_group, two_claims, verify
from psycopg.types.json import Jsonb
from reanalysis_support import analysis, evidence_rows, reanalyse, resolves_to, sentences
from verify_support import put_signoff
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import evidence_follow as F
from sqa_papers.writing import suggestions
from sqa_papers.writing.project import Who


def _claim(s, cid: str) -> dict:
    return next(c for c in s["member"].get(f"/api/projects/{s['pid']}/claims").json() if c["id"] == cid)


def test_renumbered_sentences_keep_their_evidence_verification_and_sign_off(app, fakes, monkeypatch):
    s = two_claims(app, fakes)
    file_id = s["paper"]["current_file_id"]
    gid = make_group(s, "RQ1")
    assign(s, gid, s["a"])
    verify(s, s["a"], s["b"])
    assert put_signoff(s["member"], s["groups"], gid).status_code == 200
    before = {cid: _claim(s, cid) for cid in (s["a"], s["b"])}
    old = sentences(file_id)
    ref = s["paper"]["ref"]
    decisive = {"address": f"{ref}#s:2", "item_key": "s:2", "quote": old[2]}
    who = Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"]))
    with db.connection() as conn:  # the checker's decisive item, an agent's open suggestion
        conn.execute("UPDATE claims SET check_result = coalesce(check_result, '{}') || %s WHERE id = %s",
                     (Jsonb({"decisive": decisive, "items": [{"address": f"{ref}#s:2"}]}), s["a"]))
        suggested = suggestions.create(conn, who, file_id=s["fid"], start=0, end=9, replacement="We cite it.",
                                       author_kind="agent", evidence=[{"sentence": "We cite it.",
                                                                       "address": f"{ref}#s:7"}])

    # GROBID reachable this time: three sentences found up front, a reference list, other spacing
    texts = ["A title line.", "An author line.", "An affiliation line."] + \
        [t.replace(" ", "  ", 1) if n == 2 else t for n, t in enumerate(old)]
    result = reanalyse(monkeypatch, file_id, analysis(texts, references=4))

    assert result["evidence"]["moved"] == 2 and result["evidence"]["lost"] == 0
    rows = {str(r["claim_id"]): r for r in evidence_rows(file_id)}
    assert rows[s["a"]]["item_key"] == "s:5" and resolves_to(file_id, "s:5") == texts[5]
    assert rows[s["b"]]["item_key"] == "s:6" and resolves_to(file_id, "s:6") == old[3]
    for cid in (s["a"], s["b"]):
        after = _claim(s, cid)
        assert after["review"]["status"] == "verified", after["review"]
        assert after["fingerprint"] != before[cid]["fingerprint"]  # the key is part of it, and moved
    assert group(s, gid)["signoff"]["status"] == "signed"
    with db.connection() as conn:
        check = conn.execute("SELECT check_result FROM claims WHERE id = %s", (s["a"],)).fetchone()
        moved = conn.execute("SELECT evidence FROM suggestions WHERE id = %s", (suggested["id"],)).fetchone()
    check = check["check_result"]
    assert check["decisive"]["address"] == f"{ref}#s:5" and check["decisive"]["item_key"] == "s:5"
    assert check["items"] == [{"address": f"{ref}#s:5"}]
    assert moved["evidence"] == [{"sentence": "We cite it.", "address": f"{ref}#s:10"}]  # old s:7


def test_repeated_texts_go_to_the_old_key_then_the_nearest_page():
    def item(key, text, page):
        return {"key": key, "text": text, "locator": {"page": page}}

    same = "The same sentence appears twice."
    cited = [F.Cited("s:4", same, 3), F.Cited("s:9", same, 7)]
    found = F.match(cited, [item("s:1", same, 1), item("s:4", same, 3), item("s:8", same, 7)])
    assert found[cited[0]].key == "s:4" and found[cited[1]].key == "s:8"  # one item per cited sentence
    assert all(m.exact for m in found.values())
    assert F.normalise("Hyph- enated “quote”  text") == F.normalise("Hyphenated \"quote\" text")
