"""Guard (ADR 2 §6): the deterministic number check compares every number a claim's sentence states
with the values of its cited data, allowing for the sentence's rounding and % ↔ fraction. It catches
70.2 vs 72.0, accepts 70.2 % vs 0.702, skips years and references to parts of the paper, and only ever
caps a ``supported`` verdict at ``partially``. In the checker it runs beside the judge: a claim on a
results row whose number is wrong is ``partly`` with ``check_result.numbers``, one whose number is
right in another notation stays ``supports``."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from sources_support import claim_on_sentence, upload
from verify_support import setup_project
from writing_fakes import fakes  # noqa: F401

from sqa_papers import llm
from sqa_papers.sources import number_check
from sqa_papers.writing import link_check

ROW = "model | accuracy\nours | 0.702"


def _check(sentence: str, *texts: str) -> dict | None:
    return number_check.check(sentence, list(texts))


@pytest.mark.parametrize("sentence, data", [
    ("Our tool reaches 70.2% accuracy.", ROW),
    ("Our tool reaches 70.2\\% accuracy.", ROW),
    ("Our tool reaches 70.2 percent accuracy.", ROW),
    ("Our tool reaches an accuracy of 0.70.", ROW),
    ("Our tool reaches 70% accuracy.", ROW),
    ("Precision is 87.3\\,\\% on average.", "precision | 0.8731"),
    ("The F1 score is 87.3.", "f1 | 0.873"),
    ("It drops by 3.2 points.", "delta | -3.2"),
    ("Precision is 0.87.", "precision | 87.3%"),
    ("We processed 1,234 files and 10\\,000 lines.", "files | lines\n1234 | 10000"),
    ("Recall was 0,81.", "recall | 0.81"),
    ("A loss of 0.0025 is reached.", '{\n  "loss": 2.5e-3\n}'),
])
def test_matching_numbers_in_another_notation_or_rounded_are_accepted(sentence, data):
    result = _check(sentence, data)
    assert result is not None and result["missing"] == [], result


def test_a_wrong_number_is_caught_with_the_closest_cited_value():
    result = _check("Our tool reaches 72.0% accuracy.", "model | accuracy\nours | 70.2%")
    assert result["missing"] == ["72.0%"] and result["closest"] == {"72.0%": "70.2%"}
    assert _check("Our tool reaches 72.0 accuracy.", "ours | 70.2")["missing"] == ["72.0"]
    assert _check("Our tool reaches 70.2 accuracy.", "ours | 72.0")["missing"] == ["70.2"]
    assert _check("Our tool reaches 70.3% accuracy.", ROW)["missing"] == ["70.3%"]
    assert _check("We ran 3 seeds.", "seed | 0.03")["missing"] == ["3"]  # no fraction for a plain count


def test_years_part_references_and_glued_numbers_are_not_checked():
    sentence = ("In 2021, RQ1 of Table~3 (Section 4.1, Fig. 2, see \\ref{tab:9}) shows the F1 "
                "of GPT4 at 70.2%.")
    assert [n.text for n in number_check.sentence_numbers(sentence)] == ["70.2%"]
    assert _check("No numbers here.", ROW) is None
    assert _check("It reaches 70.2%.", "no numbers in this span") is None


def test_a_miss_caps_only_a_supported_verdict_at_partially():
    numbers = {"matched": [], "missing": ["72.0"], "closest": {"72.0": "70.2"}}
    capped = number_check.apply({"label": "supported", "rationale": "Row 3 says so."}, numbers)
    assert capped["label"] == "partially"
    assert capped["rationale"] == "Row 3 says so. Not in the cited data: 72.0 (closest cited value: 70.2)."
    for label in ("partially", "refuted", "not_found"):
        assert number_check.apply({"label": label, "rationale": ""}, numbers)["label"] == label
    fine = {"label": "supported", "rationale": ""}
    assert number_check.apply(fine, {"matched": ["70.2"], "missing": [], "closest": {}}) is fine
    assert number_check.apply(fine, None) is fine


def _supported(*_a, **_k) -> str:
    return '{"label": "supported", "evidence": ["E1"], "rationale": "The row states it."}'


def test_the_checker_caps_a_claim_whose_number_misses_the_cited_row(app, fakes, monkeypatch):
    s = setup_project(app, fakes, text=("\\documentclass{article}\n\\begin{document}\n"
                                "Our tool reaches 72.0\\% accuracy.\nOur tool reaches 70.2\\% accuracy.\n"
                                "\\end{document}\n"))
    upload(s["member"], s["pid"], "model,accuracy\nbaseline,0.61\nours,0.702\n", name="results.csv")
    wrong = claim_on_sentence(s, ["src:results-csv#row:2"], sentence="Our tool reaches 72.0\\% accuracy.")
    right = claim_on_sentence(s, ["src:results-csv#row:2"], sentence="Our tool reaches 70.2\\% accuracy.")
    monkeypatch.setattr(llm, "chat_completion", _supported)
    caught = link_check.check_claim(s["pid"], wrong)
    assert caught["verdict"] == "partly" and caught["numbers"] == {"matched": [], "missing": ["72.0%"]}
    assert "Not in the cited data: 72.0% (closest cited value: 0.702)" in caught["rationale"]
    fine = link_check.check_claim(s["pid"], right)
    assert fine["verdict"] == "supports" and fine["numbers"] == {"matched": ["70.2%"], "missing": []}
