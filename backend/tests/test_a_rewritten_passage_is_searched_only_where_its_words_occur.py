"""Guard (docs/develop/anchors.md): a claim whose sentence was rewritten beyond recognition is looked for
in every text file each time claims are read. The approximate matcher is a Python loop, so it only reads
the places that share fragments with the quote, and an unchanged text is not searched twice. (Reading a
whole thesis per such claim took two seconds in each request of the claims page.)
"""

from __future__ import annotations

import random

import pytest

from sqa_papers.ydocs import textquote

QUOTE = "Modular systems tolerate more faults than monolithic ones when their parts are isolated."
WORDS = "agent model review paper quality result method design rationale study prompt answer".split()


@pytest.fixture
def read(monkeypatch):
    """Sizes of the texts the slow matcher was given."""
    textquote._found.clear()
    sizes: list[int] = []
    real = textquote._bitap
    monkeypatch.setattr(textquote, "_bitap", lambda text, *a: sizes.append(len(text)) or real(text, *a))
    return sizes


def filler(chars: int) -> str:
    rng = random.Random(7)
    return " ".join(rng.choice(WORDS) for _ in range(chars // 6))


def test_an_edited_sentence_is_found_in_a_long_text_by_reading_little_of_it(read):
    edited = "Modular systems often tolerate more faults than monoliths when all parts are well isolated."
    before = filler(200_000)
    text = f"{before} {edited} {filler(200_000)}"
    found = textquote.search(text, QUOTE, "", "", 0)
    assert found is not None and abs(found.start - len(before) - 1) <= 2
    assert sum(read) < 10_000


def test_a_text_without_it_costs_nothing_and_is_not_searched_again(read, monkeypatch):
    text = filler(400_000)
    assert textquote.search(text, QUOTE, "", "", 100) is None
    assert sum(read) < 10_000
    monkeypatch.setattr(textquote, "_places", lambda *a: pytest.fail("searched twice"))
    assert textquote.search(text, QUOTE, "", "", 100) is None


def test_an_edit_of_the_text_is_searched_anew(read):
    text = filler(5_000)
    assert textquote.search(text, QUOTE, "", "", 0) is None
    pasted = text + " " + QUOTE.replace("Modular", "Layered")
    assert textquote.search(pasted, QUOTE, "", "", 0) is not None


def test_the_kept_results_stay_few(monkeypatch):
    monkeypatch.setattr(textquote, "_KEEP", 3)
    for n in range(6):
        textquote.search(filler(600) + str(n), QUOTE, "", "", 0)
    assert len(textquote._found) <= 3
