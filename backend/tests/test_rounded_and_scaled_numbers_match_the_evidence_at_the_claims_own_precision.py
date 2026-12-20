"""Guard: a number in a claim matches the evidence at the precision the claim writes it with. A scale
word or suffix scales number and precision (*1.1 million* ↔ 1,085,074), a hedged integer is precise to
its last non-zero digit (*about 354,000* ↔ 353,727), trailing zeros of a cited value do not matter
(*4.1* ↔ 4.10), and thousands separators, thin spaces and decimal commas are read in the evidence. An
unhedged *354,000* still needs 353,500–354,500, and a wrong number is still caught. The same matcher
serves the claim checker over paper text (``access.verify``) and over cited data."""

import pytest

from sqa_papers.access.verify import apply_number_check, missing_numbers, number_report
from sqa_papers.sources import number_check


@pytest.mark.parametrize("claim, evidence", [
    ("The corpus holds about 354,000 files.", "| files | 353,727 |"),
    ("The corpus holds roughly 350{,}000 files.", "| files | 353,727 |"),
    ("The crawl covers 1.1 million pages.", "| pages | 1,085,074 |"),
    ("The crawl covers 1.1M pages.", "| pages | 1,085,074 |"),
    ("The crawl covers about 354 thousand files.", "| files | 353,727 |"),
    ("The run took 4.1 CPU core-hours.", "| core-hours | 4.10 |"),
    ("The corpus holds 353,727 files.", "files: 353 727"),
    ("The corpus holds 353\\,727 files.", "files: 353\\,727"),
    ("Accuracy was 93.4\\%.", "Die Genauigkeit lag bei 93,4 %."),
    ("It ran on $\\approx$ 2,000 machines.", "1,960 machines were used."),
])
def test_rounded_scaled_and_differently_written_numbers_match(claim, evidence):
    assert missing_numbers(claim, evidence) == [], number_check.sentence_numbers(claim)


@pytest.mark.parametrize("claim, evidence, missing", [
    ("The corpus holds 354,000 files.", "| files | 353,727 |", ["354,000"]),
    ("The crawl covers 1.2 million pages.", "| pages | 1,085,074 |", ["1.2 million"]),
    ("The run took 4.2 CPU core-hours.", "| core-hours | 4.10 |", ["4.2"]),
    ("The corpus holds about 360,000 files.", "| files | 353,727 |", ["360,000"]),
])
def test_wrong_or_unhedged_rounded_numbers_are_still_caught(claim, evidence, missing):
    assert missing_numbers(claim, evidence) == missing


def test_the_report_names_matched_and_missing_numbers_and_the_cap_says_it_came_from_them():
    claim = "About 354,000 files and 1.1 million pages took 5.0 core-hours."
    evidence = "files 353,727; pages 1,085,074; core-hours 4.10"
    assert number_report(claim, evidence) == {"matched": ["354,000", "1.1 million"], "missing": ["5.0"]}
    assert number_report("No numbers here.", evidence) is None
    capped = apply_number_check({"label": "supported", "evidence": ["s:1"], "rationale": "Fully supported."},
                                claim, evidence)
    assert capped["label"] == "partially" and capped["capped_by"] == "numbers"
    assert capped["missing_numbers"] == ["5.0"]
