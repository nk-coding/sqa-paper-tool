"""Guard: an entry sqa-refs.bib generates from a paper's metadata compiles with pdflatex whatever its title,
authors or venue contain. ``& % $ # _ ~ ^ \\`` are escaped outside inline math (``& % #`` inside it too);
what already is LaTeX (``\\&``, ``\\'e``, ``$O(n^2)$``) stays, so escaping twice changes nothing; ``doi`` and
``eprint`` stay verbatim. Stored (imported or edited) entries are written as BibTeX and kept as they are.

The compile check runs against ``SQA_TEST_COMPILER_URL`` or the configured ``COMPILER_URL`` and skips when
no compiler answers (CI without the TeX image)."""

from __future__ import annotations

import json
import os
import urllib.request
import uuid

import pytest

from sqa_papers.bibtex import BibEntry, _generated, latex_text, parse_entries, serialize


def _meta(title: str, authors=("Ada Lovelace",), venue: str = "", doi: str = "", arxiv: str = "") -> dict:
    return {"bibtex_key": None, "authors": [{"name": a} for a in authors], "year": 2024, "title": title,
            "venue": venue, "doi": doi, "arxiv_id": arxiv}


TRICKY = [
    _meta("Building a Q&A System for 100% of #hashtags_and snake_case"),
    _meta("Costs of $5 and $10 ~ 2^10 per C:\\1 run", venue="Proc. R&D_Conf #3"),
    _meta("Learning in $O(n^2)$ with $x_1$ and \\'el\\`eve \\& friends",
          authors=("Jos\\'e O'Brien", "T. Ng")),
    _meta("Plain title", doi="10.1000/a_b<c>", arxiv="2401.01234"),
]


@pytest.mark.parametrize(("raw", "escaped"), [
    ("Q&A System", "Q\\&A System"),
    ("100% of #tags_x", "100\\% of \\#tags\\_x"),
    ("$5 and $10", "\\$5 and \\$10"),
    ("a ~ b ^ c", "a \\textasciitilde{} b \\textasciicircum{} c"),
    ("C:\\1 path", "C:\\textbackslash{}1 path"),
    ("in $O(n^2)$ & $x_1 % y$", "in $O(n^2)$ \\& $x_1 \\% y$"),
    ("R\\&D \\'ecole \\textbf{bold}", "R\\&D \\'ecole \\textbf{bold}"),
])
def test_text_is_escaped_and_latex_stays(raw, escaped):
    assert latex_text(raw) == escaped
    assert latex_text(escaped) == escaped  # idempotent: never double-escaped


def test_generated_fields_are_escaped_but_identifiers_stay_verbatim():
    entry = _generated(_meta("Q&A", authors=("A_B Lab",), venue="R&D", doi="10.1000/a_b", arxiv="2401.01234"),
                       set())
    assert entry.fields["title"] == "Q\\&A" and entry.fields["journal"] == "R\\&D"
    assert entry.fields["author"] == "A\\_B Lab"
    assert entry.fields["doi"] == "10.1000/a_b" and entry.fields["eprint"] == "2401.01234"


def test_the_serialised_entry_still_parses_as_one_entry():
    text = serialize([_generated(m, set()) for m in TRICKY])
    assert len(parse_entries(text)) == len(TRICKY)


def test_a_stored_entry_is_kept_as_written():
    text = serialize([BibEntry("k", "misc", {"title": "Q\\&A {\\LaTeX} $x_1$"})])
    assert "title = {Q\\&A {\\LaTeX} $x_1$}," in text


@pytest.fixture(scope="module")
def compiler_url() -> str:
    from sqa_papers.config import settings

    url = (os.environ.get("SQA_TEST_COMPILER_URL") or settings.compiler_url).rstrip("/")
    try:
        with urllib.request.urlopen(f"{url}/health", timeout=3) as resp:
            if json.load(resp).get("ok") is True:
                return url
    except (OSError, ValueError):
        pass
    pytest.skip(f"no compiler at {url}")


MAIN = ("\\documentclass{article}\n\\usepackage[T1]{fontenc}\n\\usepackage{url}\n\\usepackage{hyperref}\n"
        "\\providecommand{\\doi}[1]{\\url{#1}}\n\\begin{document}\n\\nocite{*}\n\\bibliographystyle{%s}\n\\bibliography{refs}\n\\end{document}\n")


@pytest.mark.parametrize("style", ["plain", "plainurl", "IEEEtran", "splncs04", "plaindin"])
def test_tricky_generated_entries_compile_with_pdflatex(compiler_url, style):
    from db_fixtures import override

    from sqa_papers.builds import client, logparse

    taken: set[str] = set()
    bib = serialize([_generated(m, taken) for m in TRICKY])
    files = {"main.tex": (MAIN % style).encode(), "refs.bib": bib.encode()}
    with override(compiler_url=compiler_url):
        result, out = client.compile(f"bib-{uuid.uuid4().hex[:6]}", "pdflatex", "main.tex", files, 120)
    log = out.get("output.log", b"").decode(errors="replace")
    diags = logparse.parse(log, out.get("output.blg", b"").decode(errors="replace") or None)
    errors = [d for d in diags if d["severity"] == "error"]
    assert result["status"] == "success" and not errors, (bib, errors)
