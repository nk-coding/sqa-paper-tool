"""Guard (ADR 10, amendment): ``access.wording`` finds a paper's wording in an answer whatever its line
breaks, punctuation or spacing, also across sentence borders, and leaves shared terms, the title and
bibliography entries alone."""

from sqa_papers.access.wording import copied_spans

PAPER = [
    "We inject latency into randomly chosen services and observe how their callers' retry policies react.",
    "Seventeen of the twenty services amplified the delay because their retries were not bounded.",
    "Bounded retries with jitter removed the amplification in every service we tested.",
]
TITLE = "Retry Storms: An Empirical Study of Latency Amplification in Microservice Architectures"


def cut(text: str, **kw) -> list[str]:
    return [text[a:b] for a, b in copied_spans(text, PAPER, **kw)]


def test_a_copied_sentence_is_found_and_nothing_around_it():
    [span] = cut(f"The authors write: {PAPER[1]} That is all.")
    assert span == PAPER[1].rstrip(".")


def test_spacing_case_and_hyphenation_do_not_hide_a_copy():
    for disguised in (" ".join(PAPER[0]), PAPER[0].upper(), PAPER[0].replace("latency", "la-\ntency")):
        assert cut(disguised), disguised


def test_a_run_over_the_border_of_two_sentences_is_found():
    assert cut("their retries were not bounded. Bounded retries with jitter removed the amplification")


def test_a_paraphrase_with_the_papers_terms_and_numbers_passes():
    assert cut("Delays were injected into 20 services; 17 made them worse, since callers retried without a "
               "limit. Bounded retries with jitter fixed this everywhere.") == []


def test_an_answer_pieced_together_from_short_copies_is_found():
    pieces = ["randomly chosen services and observe how their",
              "services amplified the delay because their",
              "jitter removed the amplification in every service",
              "inject latency into randomly chosen services",
              "twenty services amplified the delay because",
              "observe how their callers' retry policies react"]
    assert all(not cut(p) for p in pieces), "each alone is short enough"
    assert len(cut("; ".join(pieces))) == len(pieces)


def test_the_title_and_a_bibliography_entry_may_be_named_whole():
    entry = "Nygard, M.: Release It! Design and Deploy Production-Ready Software. Pragmatic Bookshelf, 2018"
    secrets = [*PAPER, f"This study, {TITLE}, builds on work such as {entry}."]
    text = f"It is called {TITLE}. It builds on {entry}."
    assert copied_spans(text, secrets)
    assert not copied_spans(text, secrets, public=[TITLE, entry])
