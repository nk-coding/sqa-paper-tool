"""Guards: the LaTeX/BibTeX/Biber log parser (port of LaTeX Workshop) finds errors, undefined
references, bad boxes and bibliography problems and maps them to project-relative files and lines.

Fixtures under tests/fixtures/builds/ are real logs from the compile service (TeX Live 2026,
latexmk -outdir=sqa-out -jobname=output, max_print_line=10000)."""

from __future__ import annotations

from pathlib import Path

from sqa_papers.builds import logparse

FIX = Path(__file__).parent / "fixtures" / "builds"


def _read(name: str) -> str:
    return (FIX / name).read_text("utf-8")


def _find(diags: list[dict], **want) -> dict:
    for d in diags:
        if all(d.get(k) == v if k != "message" else v in d["message"] for k, v in want.items()):
            return d
    raise AssertionError(f"no diagnostic {want} in {diags}")


def test_an_undefined_macro_in_an_included_file_points_at_that_file_and_line():
    diags = logparse.parse(_read("biblatex-biber.log"), _read("biblatex-biber.blg"))
    err = _find(diags, severity="error", source="latex", message="Undefined control sequence")
    assert (err["file"], err["line"]) == ("sections/a.tex", 2)
    assert "\\badmacro" in err["raw"]


def test_undefined_citations_and_references_are_warnings_on_the_citing_line():
    diags = logparse.parse(_read("biblatex-biber.log"), None)
    for key in ("knuth", "nokey", "sec:missing"):
        warn = _find(diags, severity="warning", message=f"`{key}`")
        assert (warn["file"], warn["line"]) == ("main.tex", 6)
    # Both quote styles (`key' in older LaTeX, 'key' in 2025+) are recognised.
    assert _find(logparse.parse(_read("bibtex.log"), None), message="`ghost`")["line"] == 5


def test_bad_boxes_are_reported_with_their_paragraph_line():
    diags = logparse.parse(_read("biblatex-biber.log"), None)
    box = _find(diags, severity="badbox")
    assert (box["file"], box["line"]) == ("sections/a.tex", 3)
    assert box["message"].startswith("Overfull \\hbox")
    assert logparse.counts(diags)["badboxes"] == 1


def test_biber_syntax_errors_point_into_the_bib_file():
    diags = logparse.parse(_read("biblatex-biber.log"), _read("biblatex-biber.blg"))
    err = _find(diags, source="biber", severity="error")
    assert (err["file"], err["line"]) == ("refs.bib", 3)
    assert "syntax error" in err["message"]


def test_bibtex_errors_and_missing_entries_are_found():
    diags = logparse.parse(_read("bibtex.log"), _read("bibtex.blg"))
    err = _find(diags, source="bibtex", severity="error")
    assert (err["file"], err["line"], err["message"]) == ("refs.bib", 2, "You're missing a field name")
    _find(diags, source="bibtex", severity="warning", message='database entry for "ghost"')
    _find(diags, source="latex", severity="error", message="File `figs/missing' not found", line=6)


def test_a_fatal_error_yields_errors_and_no_tex_live_paths():
    diags = logparse.parse(_read("fatal.log"), None)
    _find(diags, severity="error", message="doesnotexist.sty' not found")
    _find(diags, severity="error", message="Emergency stop", file="main.tex", line=3)
    assert all(d["file"] is None or not d["file"].startswith("/") for d in diags)


def test_info_chatter_is_skipped_and_counts_add_up():
    diags = logparse.parse(_read("biblatex-biber.log"), _read("biblatex-biber.blg"))
    assert not [d for d in diags if d["severity"] == "info"]
    assert logparse.counts(diags) == {"errors": 2, "warnings": 5, "badboxes": 1}


SYNTHETIC = r"""This is pdfTeX
(/work/./main.tex (/usr/local/texlive/2026/texmf-dist/tex/latex/base/article.cls
Document Class: article
) (/work/./chapters/one.tex
Underfull \hbox (badness 10000) in paragraph at lines 12--14
[]\OT1/cmr/m/n/10 text

Package hyperref Warning: Token not allowed in a PDF string (Unicode):
(hyperref)                removing `math shift' on input line 21.

(/usr/local/texlive/2026/texmf-dist/tex/latex/tools/xspace.sty
/usr/local/texlive/2026/texmf-dist/tex/latex/tools/xspace.sty:40: Undefined control sequence.
l.40 \broken

)
Overfull \vbox (12.0pt too high) has occurred while \output is active [3]
)
./main.tex:9: LaTeX Error: Environment foo undefined.

See the LaTeX manual or LaTeX Companion for explanation.
l.9 \begin{foo}

)"""


def test_the_file_stack_maps_sandbox_paths_and_attributes_package_errors_to_the_project():
    diags = logparse.parse(SYNTHETIC, None)
    under = _find(diags, message="Underfull \\hbox (badness 10000)")
    assert (under["file"], under["line"], under["severity"]) == ("chapters/one.tex", 12, "badbox")
    warn = _find(diags, severity="warning", message="Package hyperref: Token not allowed")
    assert (warn["file"], warn["line"]) == ("chapters/one.tex", 21)
    inside_sty = _find(diags, severity="error", message="Undefined control sequence")
    assert (inside_sty["file"], inside_sty["line"]) == ("chapters/one.tex", None)
    output = _find(diags, message="Overfull \\vbox (12.0pt too high) in page 3")
    assert output["file"] == "chapters/one.tex"
    env = _find(diags, message="Environment foo undefined.")
    assert (env["file"], env["line"]) == ("main.tex", 9)


def test_project_paths_never_escape_the_project():
    assert logparse.project_path("/work/sub/x.tex") == "sub/x.tex"
    assert logparse.project_path("./a/../b.tex") == "b.tex"
    assert logparse.project_path("../etc/passwd") is None
    assert logparse.project_path("/usr/share/x.sty") is None
    assert logparse.project_path("sqa-out/output.aux", "thesis.tex") == "thesis.tex"
    assert logparse.project_path("sqa-out/chapter.aux") is None
