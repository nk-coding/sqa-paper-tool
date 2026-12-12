"""Guard: the sentences an agent's write touched are exactly the ones its new text lies in. A sentence
appended right before an existing one is recorded alone; the following sentence (which the new text
only borders) is not, so it never shows up as the agent's unsupported statement. Reflowing text
(one sentence per line: spaces become newlines) writes no sentence at all."""

from sqa_papers.writing import statements


def _touched(before: str, after: str) -> list[str]:
    ranges = statements.written_ranges(before, after)
    return [after[s:e].strip() for s, e in statements._sentences(after, ranges)]


def test_an_appended_sentence_is_recorded_without_the_next_one():
    before = "First sentence about prior work stays. Casillo et al. built a dataset of commits."
    added = " Prior studies have shown that multi-agent setups reduce errors."
    after = before.replace("stays.", "stays." + added)
    assert _touched(before, after) == [added.strip()]


def test_an_edit_inside_a_sentence_records_that_sentence_only():
    before = "One sentence is here today. Another sentence follows it now."
    after = before.replace("is here", "is clearly here")
    assert _touched(before, after) == ["One sentence is clearly here today."]


def test_reflowing_to_one_sentence_per_line_records_nothing():
    before = "Prior work studied rationale \\cite{a}. Later work used LLMs \\cite{b}. We extend both."
    after = before.replace(". ", ".\n")
    assert _touched(before, after) == []
