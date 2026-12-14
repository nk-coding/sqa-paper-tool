"""Guard (ADR 2 §3, §6): evidence whose span does not map onto a source's new version (its lines were
deleted) or whose source was removed is ``lost``: it stays pinned to its last version (people still see
what was cited), the claim's fingerprint changes (``changed`` for its reviewers), and the checker answers
``cannot_judge`` for it until a person re-attaches it, without asking the model about a stale span."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import CODE, claim, claim_on_sentence, setup, upload, verify
from writing_fakes import fakes  # noqa: F401

from sqa_papers import llm
from sqa_papers.writing import link_check


def _no_model(*_a, **_k):
    raise AssertionError("the judge must not be asked about lost evidence")


def test_deleted_lines_lose_the_evidence_and_the_checker_cannot_judge_it(app, fakes, monkeypatch):
    s = setup(app, fakes)
    v1 = upload(s["member"], s["pid"], CODE).json()["head"]["version"]
    cid = claim_on_sentence(s, ["src:eval-py#L3-L4"])
    verify(s, cid)
    shorter = "".join(line + "\n" for line in CODE.splitlines() if not line.startswith(("line 3", "line 4")))
    assert upload(s["member"], s["pid"], shorter, key="eval-py").json()["new_version"] is True

    after = claim(s["member"], s, cid)
    (item,) = after["evidence"]
    assert item["state"] == "lost" and item["address"] == f"src:eval-py@{v1}#L3-L4"
    assert item["text"].startswith("line 3 of")  # pinned to what was cited
    assert after["review"]["status"] == "changed"

    monkeypatch.setattr(llm, "chat_completion", _no_model)
    result = link_check.check_claim(s["pid"], cid)
    assert result["verdict"] == "cannot_judge" and "lost" in result["rationale"]
    assert result["items"][0]["reason"].startswith("lost")
    assert claim(s["member"], s, cid)["status"] == "unchecked"


def test_removing_a_source_loses_its_evidence_and_keeps_its_key_reserved(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CODE)
    cid = claim_on_sentence(s, ["src:eval-py#L2"])
    verify(s, cid)
    gone = s["member"].delete(f"/api/projects/{s['pid']}/sources/eval-py")
    assert gone.status_code == 200 and gone.json()["claims_changed"] == [cid]
    after = claim(s["member"], s, cid)
    assert after["evidence"][0]["state"] == "lost" and after["evidence"][0]["removed"] is True
    assert after["review"]["status"] == "changed"
    assert s["member"].get(f"/api/projects/{s['pid']}/sources/eval-py").status_code == 404
    assert upload(s["member"], s["pid"], CODE).json()["key"] == "eval-py-2"
