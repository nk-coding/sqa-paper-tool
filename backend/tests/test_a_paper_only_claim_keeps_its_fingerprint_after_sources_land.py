"""Guard (ADR 2 §5, §12): sources extend the claim fingerprint without touching paper evidence. A claim
whose evidence is papers only gets exactly the hash it had before sources existed (its keys stay
``<paper id>#<item key>``), so no existing review turns ``changed`` when sources land or when other
claims cite them; source evidence adds keys that cover the cited span."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import CODE, SENTENCE, claim, claim_on_sentence, setup, upload, verify
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import anchored, review

PAPER_IDS = ["11111111-1111-1111-1111-111111111111#s:2", "22222222-2222-2222-2222-222222222222#fig:3"]


def test_the_fingerprint_formula_is_the_one_reviews_were_stored_with():
    # Literal computed with the formula of migration 013 (normalised sentence + sorted paper keys).
    assert review.fingerprint("Prior work~reported  it \\cite{k2}. % note", PAPER_IDS) == \
        "b13bc434c0b8bb3d28da959107a69deb"


def test_a_paper_only_claim_keeps_its_hash_and_its_review_while_sources_are_cited(app, fakes):
    s = setup(app, fakes)
    paper_claim = claim_on_sentence(s, [f"{s['paper']['ref']}#s:2"])
    with db.connection() as conn:
        keys = review.evidence_keys(conn, [paper_claim])[paper_claim]
        row = conn.execute("SELECT anchor_id FROM claims WHERE id = %s", (paper_claim,)).fetchone()
        quote = anchored.resolve(conn, str(row["anchor_id"]))["quote"]
    assert keys == [f"{s['paper']['id']}#s:2"]
    before = claim(s["member"], s, paper_claim)["fingerprint"]
    assert before == review.fingerprint(quote, keys)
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
