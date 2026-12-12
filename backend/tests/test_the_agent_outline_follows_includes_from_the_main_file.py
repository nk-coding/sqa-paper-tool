"""Guard: ``project_outline`` (writing/outline.py) lists headings in reading order from the main file
through \\input/\\include, skips commented-out headings and names files no root reaches."""

from sqa_papers.writing import outline

TEXTS = {
    "main.tex": "\\documentclass{article}\n\\begin{document}\n\\section{Intro}\\label{sec:intro}\n"
                "\\input{sections/method}\n% \\section{Old}\n\\section*{Results \\& {Discussion}}\n"
                "\\end{document}\n",
    "sections/method.tex": "\\subsection[short]{Method}\nText.\n\\include{sections/method}\n",
    "draft.tex": "\\section{Draft only}\n",
}


def test_headings_come_in_reading_order_with_path_line_and_label():
    out = outline.outline(TEXTS, "main.tex")
    assert [(e["level"], e["title"], e["path"], e["line"]) for e in out["entries"]] == [
        ("section", "Intro", "main.tex", 3),
        ("subsection", "Method", "sections/method.tex", 1),
        ("section", "Results \\& {Discussion}", "main.tex", 6),
    ]
    assert out["entries"][0]["label"] == "sec:intro"
    assert out["unreached"] == ["draft.tex"]


def test_without_a_main_file_every_file_is_a_root():
    out = outline.outline(TEXTS, "missing.tex")
    assert {e["title"] for e in out["entries"]} >= {"Draft only", "Intro", "Method"}
    assert out["unreached"] == []
