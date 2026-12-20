"""Guard (ADR 2 §8, CLAUDE.md "agent tokens get open material whole, confidential only as capped
excerpts"): every source starts open (decision 2026-12-14) and a token reads it whole, raw bytes
included. Once a member marks it confidential, a token gets only capped excerpts charged against a
per-user per-source 24 h budget (``audit_log.source_id``), never the raw bytes; claim views carry its
evidence with text charged against the same budget, and as address and locator only (``text_withheld``)
once the budget is spent (ADR 10, answer 1). Tokens cannot flip the flag, and the browser routes
(uncapped) are closed to them."""
# ruff: noqa: F811

from db_fixtures import app, override, temp_db  # noqa: F401
from sources_support import claim_on_sentence, setup, tool, upload
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.access import budget

LONG = "".join(f"value {n:03d} = compute(step={n})  # forty characters\n" for n in range(1, 101))


def _audited(s) -> list[dict]:
    with db.connection() as conn:
        return conn.execute("SELECT source_id, chars_returned FROM audit_log WHERE token_id = %s "
                            "AND tool = 'read_source' AND status = 'ok' ORDER BY id",
                            (s["token_id"],)).fetchall()


def test_open_sources_reach_tokens_whole_and_confidential_ones_capped(app, fakes):
    s = setup(app, fakes)
    made = upload(s["member"], s["pid"], LONG, name="run.py").json()
    assert made["confidential"] is False  # every new source starts open
    whole = tool(s["token"], "read_source", source="run-py", include_raw=True)
    assert whole.status_code == 200, whole.text
    assert len(whole.json()["lines"]) == 100 and not whole.json()["truncated"]
    assert whole.json()["raw_base64"]

    flip = s["token"].patch(f"/api/projects/{s['pid']}/sources/run-py", json={"confidential": True})
    assert flip.status_code == 403
    assert s["token"].get(f"/api/projects/{s['pid']}/sources/run-py/content").status_code == 403
    assert s["member"].patch(f"/api/projects/{s['pid']}/sources/run-py",
                             json={"confidential": True}).json()["confidential"] is True

    with override(external_max_sentences=5, external_max_chars=10_000):
        capped = tool(s["token"], "read_source", source="run-py")
        assert capped.status_code == 200 and capped.json()["truncated"] is True
        assert [line["no"] for line in capped.json()["lines"]] == [1, 2, 3, 4, 5]
        assert tool(s["token"], "read_source", source="run-py", include_raw=True).status_code == 403
    charged = _audited(s)[-1]
    assert str(charged["source_id"]) == made["id"]
    meta = capped.json()["meta"]  # the version's meta is source text too (ADR 3 §8), charged after the lines
    assert meta and charged["chars_returned"] == sum(len(line["text"]) for line in capped.json()["lines"]) + \
        budget.text_size(meta)

    used = sum(r["chars_returned"] for r in _audited(s))  # every read of the source in 24 h counts
    with override(external_budget_chars_per_paper=used + 20):
        last = tool(s["token"], "read_source", source="run-py", selector="L11-L20").json()
        assert last["truncated"] and len(last["lines"]) == 1 and len(last["lines"][0]["text"]) <= 20
        refused = tool(s["token"], "read_source", source="run-py", selector="L21")
        assert refused.status_code == 429 and refused.json()["code"] == "budget_exhausted"


def test_claim_views_give_tokens_the_text_of_confidential_spans_charged_to_the_budget(app, fakes):
    s = setup(app, fakes)
    made = upload(s["member"], s["pid"], LONG, name="run.py").json()
    cid = claim_on_sentence(s, ["src:run-py#L2-L3"])
    s["member"].patch(f"/api/projects/{s['pid']}/sources/run-py", json={"confidential": True})
    listed = tool(s["token"], "list_project_claims").json()["claims"]
    (item,) = next(c for c in listed if c["id"] == cid)["evidence"]
    assert item["address"].startswith("src:run-py@") and item["locator"]["start"] == 2
    assert "compute(step=2)" in item["text"] and item["confidential"] is True
    with db.connection() as conn:
        charged = conn.execute("SELECT source_id, chars_returned FROM audit_log WHERE token_id = %s "
                               "AND tool = 'list_project_claims' AND source_id IS NOT NULL",
                               (s["token_id"],)).fetchall()
    assert [(str(r["source_id"]), r["chars_returned"]) for r in charged] == [(made["id"], len(item["text"]))]
    with override(external_budget_chars_per_paper=1):
        spent = tool(s["token"], "list_project_claims").json()["claims"]
    (item,) = next(c for c in spent if c["id"] == cid)["evidence"]
    assert item["text"] is None and item["text_withheld"] and item["locator"]["start"] == 2
    sources = tool(s["token"], "list_sources").json()["sources"]
    assert [x["confidential"] for x in sources if x["key"] == "run-py"] == [True]
