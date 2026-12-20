"""Guard: claim verdicts cite only candidate sentences, and numbers must occur in the evidence."""

import json

from sqa_papers import llm_mock
from sqa_papers.access.verify import apply_number_check, missing_numbers, parse_verdict


def test_invented_evidence_is_dropped_and_turns_support_into_not_found():
    raw = json.dumps({"label": "supported", "evidence": ["s:999"], "rationale": "x"})
    verdict = parse_verdict(raw, {"s:1", "s:2"})
    assert verdict["label"] == "not_found" and verdict["dropped_evidence"] == ["s:999"]


def test_malformed_answers_become_not_found():
    assert parse_verdict("I think it is supported", {"s:1"})["label"] == "not_found"
    fenced = '<think>hm</think>```json\n{"label": "Partially", "evidence": ["s:1"]}\n```'
    assert parse_verdict(fenced, {"s:1"})["label"] == "partially"


def test_a_number_missing_from_the_evidence_downgrades_support():
    claim, evidence = "accuracy rose to 93.4% on 12 tasks", "accuracy rose to 93,4 % on eleven tasks"
    assert missing_numbers(claim, evidence) == ["12"]
    assert missing_numbers(claim, "accuracy rose to 93,4 % on twelve tasks") == []
    verdict = apply_number_check({"label": "supported", "evidence": ["s:1"], "rationale": ""},
                                 "F1 of 0.82 in 2023", "an F1 of 0.80 was reached")
    assert verdict["label"] == "partially" and verdict["missing_numbers"] == ["0.82"]
    assert verdict["capped_by"] == "numbers" and "Not found in the evidence: 0.82." in verdict["rationale"]


def test_mock_judge_answers_in_the_verdict_shape():
    raw = llm_mock.complete([
        {"role": "system", "content": "VERIFY_JUDGE"},
        {"role": "user", "content": "CLAIM: transformers beat recurrent networks\n\nCANDIDATES:\n"
                                    "[s:4] (p. 2) Transformers beat recurrent networks on translation.\n"
                                    "[s:5] (p. 3) Unrelated text here."},
    ])
    verdict = parse_verdict(raw, {"s:4", "s:5"})
    assert verdict["label"] == "supported" and verdict["evidence"] == ["s:4"]
