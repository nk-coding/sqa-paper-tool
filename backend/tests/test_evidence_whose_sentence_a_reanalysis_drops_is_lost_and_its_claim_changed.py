"""Guard (docs/develop/ingest.md, "Re-analysing a file"; docs/develop/claim-verification.md): evidence
whose sentence is not in the new analysis of its file is ``lost``, like a source span that cannot follow:
its key becomes ``lost:<old key>`` (an address that names no item), it stays pinned to the quote and
locator it cited, its claim shows ``changed`` and the checker answers ``cannot_judge`` without asking the
model. A sentence whose text changed only a little is followed, and the claim shows ``changed`` too. A
lost row whose sentence comes back in a later analysis is current again. A git push of the exported
claims file keeps lost evidence; nobody can attach a lost address that is not there."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from groups_support import two_claims, verify
from reanalysis_support import analysis, evidence_rows, reanalyse, vary
from verify_support import tool
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db, llm
from sqa_papers.access.common import AccessError
from sqa_papers.writing import evidence, link_check


def _claim(s, cid: str) -> dict:
    return next(c for c in s["member"].get(f"/api/projects/{s['pid']}/claims").json() if c["id"] == cid)


def _no_model(*_a, **_k):
    raise AssertionError("the judge must not be asked about lost evidence")


def test_a_dropped_sentence_loses_its_evidence_and_a_reworded_one_is_followed(app, fakes, monkeypatch):
    s = two_claims(app, fakes)
    file_id, ref = s["paper"]["current_file_id"], s["paper"]["ref"]
    old = vary(file_id)
    verify(s, s["a"], s["b"])
    reworded = old[3].replace("Sentence 3 says", "Sentence three says")
    texts = [t for n, t in enumerate(old) if n != 2]
    texts[2] = reworded  # old s:3, now s:2

    report = reanalyse(monkeypatch, file_id, analysis(texts))["evidence"]
    assert (report["lost"], report["similar"]) == (1, 1)
    rows = {str(r["claim_id"]): r for r in evidence_rows(file_id)}
    assert rows[s["a"]]["item_key"] == "lost:s:2" and rows[s["a"]]["state"] == "lost"
    assert rows[s["b"]]["item_key"] == "s:2" and rows[s["b"]]["quote"] == reworded

    a = _claim(s, s["a"])
    (item,) = a["evidence"]
    assert item["state"] == "lost" and item["address"] == f"{ref}#lost:s:2"
    assert item["text"] == old[2] and item["locator"]["page"] == 1  # what was cited, not what is there now
    assert a["review"]["status"] == "changed"
    assert _claim(s, s["b"])["review"]["status"] == "changed"
    assert tool(s["token"], "get_item", paper=ref, key="lost:s:2").status_code == 404

    monkeypatch.setattr(llm, "chat_completion", _no_model)
    result = link_check.check_claim(s["pid"], s["a"])
    assert result["verdict"] == "cannot_judge" and "lost" in result["rationale"]


def test_a_lost_sentence_that_comes_back_is_current_and_verified_again(app, fakes, monkeypatch):
    s = two_claims(app, fakes)
    file_id = s["paper"]["current_file_id"]
    old = vary(file_id)
    verify(s, s["a"])
    reanalyse(monkeypatch, file_id, analysis([t for n, t in enumerate(old) if n != 2]))
    assert _claim(s, s["a"])["review"]["status"] == "changed"

    report = reanalyse(monkeypatch, file_id, analysis(old))["evidence"]
    assert report["restored"] == 1
    (row,) = [r for r in evidence_rows(file_id) if str(r["claim_id"]) == s["a"]]
    assert (row["item_key"], row["state"]) == ("s:2", "current")
    assert _claim(s, s["a"])["review"]["status"] == "verified"  # the very sentence that was verified


def test_lost_evidence_survives_a_git_push_but_cannot_be_made_up(app, fakes, monkeypatch):
    s = two_claims(app, fakes)
    file_id, ref = s["paper"]["current_file_id"], s["paper"]["ref"]
    reanalyse(monkeypatch, file_id, analysis([t for n, t in enumerate(vary(file_id)) if n != 2]))
    with db.connection() as conn:
        kept = evidence.attach(conn, s["a"], f"{ref}#lost:s:2", None, keep_note=True, via="git")
        assert kept["address"] == f"{ref}#lost:s:2"
        with pytest.raises(AccessError):
            evidence.attach(conn, s["b"], f"{ref}#lost:s:3", None)
    assert [r["state"] for r in evidence_rows(file_id) if str(r["claim_id"]) == s["a"]] == ["lost"]
