"""Guard: the claims scan finds every ``\\cite`` site (natbib, biblatex, starred, multicite) with
the sentence around it, and skips comments."""

from sqa_papers.writing import latex

TEXT = r"""\section{Introduction}
Transformers dominate NLP~\cite{vaswani2017}. Smith et al. report gains \citep[see][p.~5]{a,b}.
% \cite{commented} must not count
As \textcite{c} argue, e.g. in vision, it works \parencites[1]{d}[2]{e}! Next sentence.
\Citet*{f} disagree.\nocite{g}

A new paragraph by \citeauthor{h} without a full stop
\begin{figure}\caption{A figure \autocite{i}.}\end{figure}
\begin{itemize}\item First point \footcite{j}.\item Second.\end{itemize}
"""


def _sites():
    return latex.cite_sites(TEXT)


def test_every_cite_command_variant_is_found_and_comments_are_skipped():
    keys = [s["keys"] for s in _sites()]
    assert keys == [["vaswani2017"], ["a", "b"], ["c"], ["d", "e"], ["f"], ["h"], ["i"], ["j"]]
    cmds = {s["cmd"] for s in _sites()}
    assert {"cite", "citep", "textcite", "parencites", "Citet", "citeauthor", "autocite", "footcite"} == cmds
    assert all("commented" not in s["keys"] for s in _sites())


def test_nocite_counts_for_keys_but_has_no_sentence():
    assert any(c["cmd"] == "nocite" and c["keys"] == ["g"] for c in latex.find_cites(TEXT))
    assert all(s["cmd"] != "nocite" for s in _sites())


def test_each_site_carries_its_sentence_and_line():
    by_key = {s["keys"][0]: s for s in _sites()}
    assert by_key["vaswani2017"]["sentence"] == r"Transformers dominate NLP~\cite{vaswani2017}."
    assert by_key["a"]["sentence"] == r"Smith et al. report gains \citep[see][p.~5]{a,b}."
    assert by_key["c"]["sentence"].startswith(r"As \textcite{c} argue, e.g. in vision")
    assert by_key["c"]["sentence"].endswith("!")
    assert by_key["d"]["sentence"] == by_key["c"]["sentence"]
    assert by_key["f"]["sentence"] == r"\Citet*{f} disagree."
    assert by_key["h"]["sentence"] == r"A new paragraph by \citeauthor{h} without a full stop"
    assert by_key["i"]["sentence"] == r"A figure \autocite{i}."
    assert by_key["j"]["sentence"] == r"First point \footcite{j}."
    assert [by_key[k]["line"] for k in ("vaswani2017", "a", "c", "f", "h", "i", "j")] == [2, 2, 4, 5, 7, 8, 9]
    for s in _sites():
        assert TEXT[s["start"] : s["end"]] == s["sentence"]
        assert s["start"] <= s["cite_start"] < s["cite_end"] <= s["end"]


def test_a_claim_text_drops_the_citation_markup():
    assert (
        latex.strip_cites(r"Smith et al. report gains \citep[see][p.~5]{a,b}.")
        == "Smith et al. report gains."
    )
