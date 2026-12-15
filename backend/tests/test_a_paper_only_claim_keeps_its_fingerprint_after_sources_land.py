"""Guard (ADR 2 §5, §12; ADR 3 §6): the claim fingerprint formula is fixed by a literal, and sources
extend it without touching paper evidence. A paper key is ``<paper id>#<item key>=<file sha256>``, so
a claim citing papers only keeps its hash while sources land or other claims cite them, and no existing
review turns ``changed``; source evidence adds keys that cover the cited span."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import CODE, SENTENCE, claim, claim_on_sentence, setup, upload, verify
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import anchored, review

PAPER_IDS = ["11111111-1111-1111-1111-111111111111#s:2=" + "a" * 64,
             "22222222-2222-2222-2222-222222222222#fig:3=none"]


def test_the_fingerprint_formula_is_the_one_reviews_were_stored_with():
    # Literal of the formula of migration 022 (anchored text + enclosing sentence, comments kept, and
    # sorted evidence keys). The formula of 013 lives on frozen in the 022 data step (its own guard).
    quote = "Prior work~reported  it \\cite{k2}. % note"
    assert review.fingerprint(quote, PAPER_IDS, "So " + quote) == "ef5b61473505be5cf049354491164183"


def test_a_paper_only_claim_keeps_its_hash_and_its_review_while_sources_are_cited(app, fakes):
    s = setup(app, fakes)
    paper_claim = claim_on_sentence(s, [f"{s['paper']['ref']}#s:2"])
    with db.connection() as conn:
        keys = review.evidence_keys(conn, [paper_claim])[paper_claim]
        row = conn.execute("SELECT anchor_id FROM claims WHERE id = %s", (paper_claim,)).fetchone()
        anchor = anchored.resolve(conn, str(row["anchor_id"]))
        quote = anchor["quote"]
    [key] = keys
    assert key.startswith(f"{s['paper']['id']}#s:2=") and len(key.split("=")[1]) == 64
    before = claim(s["member"], s, paper_claim)["fingerprint"]
    with db.connection() as conn:
        assert before == review.fingerprint(quote, keys, review.sentences(conn, [anchor])[anchor["id"]])
    verify(s, paper_claim)

    assert upload(s["member"], s["pid"], CODE).status_code == 201
    other = claim_on_sentence(s, ["src:eval-py#L2-L3"])
    assert upload(s["member"], s["pid"], CODE.replace("line 2", "line two"), key="eval-py").status_code == 201

    after = claim(s["member"], s, paper_claim)
    assert after["fingerprint"] == before and after["review"]["status"] == "verified"
    with db.connection() as conn:
        source_keys = review.evidence_keys(conn, [other])[other]
    assert len(source_keys) == 1 and source_keys[0].startswith("src:") and "=" in source_keys[0]
    assert SENTENCE  # the claims sit on the same sentence; only their evidence differs
