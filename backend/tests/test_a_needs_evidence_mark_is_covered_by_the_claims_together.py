"""Guard (docs/develop/claim-verification.md "Needs-evidence marks"): a mark stays listed until claims
with evidence cover it together: their union covers at least half of it and every ``\\cite`` in it lies
inside one of them. One claim on the first clause of a sentence with two cites is not enough; a second
claim on the other cited clause is."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from verify_support import mark_body, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers.writing.statements import covered

TWO = ("Attention sentence models scale well \\cite{k2}, and they also transfer to new tasks with little "
       "data \\cite{k2}.")
FIRST = "Attention sentence models scale well \\cite{k2}"
SECOND = "they also transfer to new tasks with little data \\cite{k2}"


def _mark(fid: str, s: int, e: int, quote: str) -> dict:
    return {"file_id": fid, "start": s, "end": e, "quote": quote}


def test_the_union_of_claims_counts_and_every_cite_must_lie_in_one():
    quote = "aaaa \\cite{x} bbbb \\cite{y}"            # cites at 5..13 and 19..27
    m = _mark("f", 100, 100 + len(quote), quote)
    assert not covered([], m)
    assert not covered([("f", 100, 114)], m)            # half, but \cite{y} is outside
    assert covered([("f", 100, 114), ("f", 117, 127)], m)
    assert not covered([("g", 100, 127)], m)            # another file
    plain = _mark("f", 0, 20, "a sentence without a")
    assert covered([("f", 0, 6), ("f", 4, 10)], plain)  # overlapping claims count once: 10 of 20
    assert not covered([("f", 0, 6), ("f", 3, 9)], plain)


def test_two_claims_on_the_cited_clauses_settle_a_mark(app, fakes):
    s = setup_project(app, fakes)
    tool(s["token"], "edit_project_file", path="main.tex", find="We build a new tool.", replace=TWO)
    made = s["member"].post(f"/api/projects/{s['pid']}/statements", json=mark_body(s["fid"], TWO))
    assert made.status_code == 201, made.text

    def listed() -> int:
        return tool(s["token"], "list_claim_reviews", filter="unsupported").json()["counts"]["unsupported"]

    assert listed() == 1
    for clause, key in ((FIRST, "s:2"), (SECOND, "s:3")):
        linked = tool(s["token"], "link_evidence", path="main.tex", quote=clause,
                      evidence=[f"{s['paper']['ref']}#{key}"])
        assert linked.status_code == 200, linked.text
        assert listed() == (1 if clause == FIRST else 0)
