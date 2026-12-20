"""Guard (2026-12-20): an agent token reads the checker's rationale of a claim with confidential evidence
when the rationale quotes none of that evidence: no run of six words in a row (case, punctuation and
citations ignored; a shorter item when quoted whole) appears in a confidential item's text. A rationale
that quotes it stays withheld, the decisive quote and the items' rationales always are, and guests never
get any of it. Confidential source evidence (images: a vision model's words) keeps it back entirely
(test_agents_get_pixels_of_open_images_and_of_confidential_ones_only_their_size.py). Without a rationale
a ``partly`` on several items is not actionable for the agent."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb
from verify_support import SENTENCE, setup_project, tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import share
from sqa_papers.writing import claims, review
from sqa_papers.writing.project import Who

PARAPHRASE = "E1 supports the attention clause; the generalisation to many systems is stated in no item."


def _claim(app, fakes, rationale_of) -> tuple[dict, str]:
    s = setup_project(app, fakes)
    start = fakes.docs.texts[s["fid"]].index(SENTENCE)
    secret = f"{s['secret']['ref']}#s:2"
    with db.connection() as conn:
        who = Who(project_id=s["pid"], role="owner", user_id=str(s["owner"]["id"]))
        claim = claims.create(conn, who, file_id=s["fid"], start=start, end=start + len(SENTENCE),
                              evidence_refs=[{"paper": secret}, {"paper": f"{s['paper']['ref']}#s:2"}])
        text = review.confidential_texts(conn, [str(claim["id"])])[str(claim["id"])][0]
    rationale = rationale_of(text)
    result = {"verdict": "partly", "rationale": rationale, "checked": SENTENCE.split(" \\cite")[0],
              "decisive": {"address": secret, "page": 1, "rects": [], "quote": text},
              "items": [{"address": secret, "relevant": True, "rationale": text}]}
    fp = s["member"].get(f"/api/projects/{s['pid']}/claims").json()[0]["fingerprint"]
    with db.connection() as conn:
        conn.execute("UPDATE claims SET check_result = %s, check_fingerprint = %s WHERE id = %s",
                     (Jsonb(result), fp, claim["id"]))
        link = share.create_link(conn, s["pid"], "editor", "guests", None, str(s["owner"]["id"]))
    s["guest"] = TestClient(app, headers={"X-Share-Token": link["token"], "X-Guest-Name": "Gast"})
    return s, str(claim["id"])


def _check(client, s, cid) -> dict:
    items = client.get(f"/api/projects/{s['pid']}/verify").json()["items"]
    return next(i for i in items if i["id"] == cid)["check"]


def test_a_rationale_that_quotes_no_confidential_evidence_reaches_the_token(app, fakes):
    s, cid = _claim(app, fakes, lambda _text: PARAPHRASE)
    check = _check(s["token"], s, cid)
    assert check["rationale"] == PARAPHRASE and check["checked"]
    assert "quote" not in (check["decisive"] or {}) and all("rationale" not in i for i in check["items"])
    entry = next(i for i in tool(s["token"], "list_claim_reviews", filter="all").json()["items"]
                 if i["id"] == cid)
    assert entry["check"]["rationale"] == PARAPHRASE
    assert PARAPHRASE not in str(_check(s["guest"], s, cid))


def test_a_rationale_that_quotes_confidential_evidence_stays_withheld(app, fakes):
    def quoting(text: str) -> str:
        return f"Item E1 says \"{' '.join(text.split()[:6]).upper()}\", but nothing more."

    s, cid = _claim(app, fakes, quoting)
    check = _check(s["token"], s, cid)
    assert "rationale" not in check and check["verdict"] == "partly"
    assert _check(s["member"], s, cid)["rationale"].startswith("Item E1 says")


def test_the_quote_filter_ignores_case_punctuation_and_citations():
    secret = "We observe that the welding robot fails in 12% of all runs."
    assert not review.quotes_none_of("As stated: the Welding-Robot fails in 12 % of cases.", [secret])
    assert review.quotes_none_of("A welding robot is said to fail in some runs.", [secret])
    assert review.quotes_none_of("anything", [])
    assert not review.quotes_none_of("It reads: attention sentence 2 xx.", ["Attention sentence 2 xx"])
    assert review.quotes_none_of("Two words: welding robot.", ["Welding robot"])
