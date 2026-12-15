"""Guard: the search panel's include/exclude patterns keep their VS Code-like meaning now that they are
matched without a regex: ``*``/``?``/``[…]`` within a name, ``**`` for any folders, a pattern without a
slash matches a name in any folder, a folder matches everything in it, dot files are not special; more
than 16 wildcards in one pattern are refused."""

import pytest

from sqa_papers.projects import search
from sqa_papers.projects.errors import Invalid

PATHS = ["main.tex", "refs.bib", "sections/intro.tex", "sections/deep/a.tex", ".latexmkrc",
         "figs/plot.v2.png", "sections/intro.tex.bak", "a/b/c/d.tex"]

CASES = {
    "*.tex": ["main.tex", "sections/intro.tex", "sections/deep/a.tex", "a/b/c/d.tex"],
    "sections": ["sections/intro.tex", "sections/deep/a.tex", "sections/intro.tex.bak"],
    "sections/*.tex": ["sections/intro.tex"],
    "sections/**/*.tex": ["sections/intro.tex", "sections/deep/a.tex"],
    "sections/**": ["sections/intro.tex", "sections/deep/a.tex", "sections/intro.tex.bak"],
    "**/deep": ["sections/deep/a.tex"],
    "a/**/d.tex": ["a/b/c/d.tex"],
    "./main.tex": ["main.tex"],
    "/figs/": ["figs/plot.v2.png"],
    "*.v?.png": ["figs/plot.v2.png"],
    "[mr]*.*": ["main.tex", "refs.bib"],
    "[!m]*.tex": ["sections/intro.tex", "sections/deep/a.tex", "a/b/c/d.tex"],
    ".*": [".latexmkrc"],
    "*rc": [".latexmkrc"],
    "intro": [],
    "/": [],
}


@pytest.mark.parametrize("pattern", list(CASES))
def test_a_pattern_selects_what_vs_code_would(pattern):
    keep = search.path_filter(pattern, "")
    assert [p for p in PATHS if keep(p)] == CASES[pattern]


def test_exclude_wins_and_several_patterns_are_alternatives():
    keep = search.path_filter("*.tex, *.bib", "sections")
    assert [p for p in PATHS if keep(p)] == ["main.tex", "refs.bib", "a/b/c/d.tex"]


def test_a_pattern_with_more_than_sixteen_wildcards_is_refused():
    search.path_filter("*a" * 16, "")
    with pytest.raises(Invalid):
        search.path_filter("*a" * 17, "")
