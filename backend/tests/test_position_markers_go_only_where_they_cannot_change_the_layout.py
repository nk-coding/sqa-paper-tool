"""Guard for the shadow build's position markers (builds/markers.py, builds/texscan.py): markers go only
into running body text at word boundaries — never into the preamble, comments, verbatim, math,
``\\cite``/``\\ref``/``\\label`` keys, ``\\href``/``\\url`` URLs, sectioning or caption arguments,
tabular preambles or the arguments of unknown macros; never inside a word, never right after a control
word, never before a text font command's closing brace; line numbers stay; end markers never start a
paragraph. The full-compile check is test_positions_of_a_real_build_are_exact_in_the_tex_image.py."""

from __future__ import annotations

import re

from sqa_papers.builds import markers, texscan

PREAMBLE = "\\documentclass{article}\n\\usepackage{xcolor}\n\\newcommand{\\tool}[1]{#1}\n"
BODY = r"""\section{Intro text}\label{sec:intro}
Plain words here. Second sentence \cite{knuth, lamport} follows.
Math $a + b$ and \[ c d \] with \verb|v w| and \url{http://x.org/a%20b} or \href{http://y.org/p q}{link text}.
% a comment with words
\textcolor{black}{Colored words \textit{italic} end.}
\begin{verbatim}
verbatim words stay
\end{verbatim}
\begin{equation} x y z \end{equation}
\begin{tabular}{l p{3cm}} cell one & cell two \\ \end{tabular}
\caption{Caption words} \tool{argument words} after.
Some\ldots next and e.g.\@ The end.
"""
DOC = PREAMBLE + "\\begin{document}\n" + BODY + "\\end{document}\n"
MARK = re.compile(r"\\sqaPO[SE]\{\d+\}")


def _shadow(doc: str = DOC, anchors: list[dict] | None = None) -> tuple[str, markers.Instrumented]:
    inst = markers.instrument({"main.tex": doc.encode()}, "main.tex", anchors or [], 10_000)
    return inst.sources["main.tex"].decode(), inst


def _spots(shadow: str) -> list[tuple[str, str, str]]:
    """(macro, 12 characters before, 12 after) of every marker, with the other markers removed."""
    out = []
    for m in MARK.finditer(shadow):
        before = MARK.sub("", shadow[:m.start()])[-12:]
        after = MARK.sub("", shadow[m.end():])[:12]
        out.append((m.group(0)[:7], before, after))
    return out


def _between(shadow: str, start: str, end: str) -> str:
    i = shadow.index(start)
    return shadow[i:shadow.index(end, i)]


def test_removing_the_markers_gives_back_the_source_with_the_same_lines():
    shadow, inst = _shadow()
    assert inst.placed > 10
    assert shadow.startswith(markers.PRELUDE)
    assert MARK.sub("", shadow[len(markers.PRELUDE):]) == DOC
    assert shadow.count("\n") == DOC.count("\n")


def test_the_preamble_comments_verbatim_math_and_keys_get_no_marker():
    shadow, _ = _shadow()
    body = shadow[shadow.index("\\begin{document}"):]
    assert not MARK.search(shadow[len(markers.PRELUDE):shadow.index("\\begin{document}")])
    for start, end in [("\\section{", "}\\label"), ("\\label{", "}"), ("\\cite{", "} follows"),
                       ("$a", "$ and"), ("\\[", "\\] with"), ("\\verb|", "| and"), ("\\url{", "} or"),
                       ("\\href{", "}{link"), ("% a comment", "\n\\textcolor"),
                       ("\\begin{verbatim}", "\\end{verbatim}"), ("\\begin{equation}", "\\end{equation}"),
                       ("\\begin{tabular}{", "} \\sqaPOS"), ("\\caption{", "} \\tool"),
                       ("\\tool{", "} after")]:
        assert not MARK.search(_between(body, start, end)), (start, _between(body, start, end))


def test_markers_sit_at_word_boundaries_in_running_text():
    shadow, _ = _shadow()
    for macro, before, after in _spots(shadow):
        if macro == "\\sqaPOS":  # a start: a word begins right after it, after a space or an opened group
            assert after[0].isalnum() or after[0] in "`(", (before, after)
            assert before[-1] in " \n{}", (before, after)
        else:  # an end: a space, comment, closing brace or the end follows, a word or group ends before
            assert after[0] in " \n%}", (before, after)
            assert not re.search(r"\\[A-Za-z]+$", before), (before, after)
        assert not (before[-1:].isalnum() and after[:1].isalnum()), (before, after)


def test_text_arguments_get_markers_and_italic_correction_stays_intact():
    shadow, _ = _shadow()
    assert re.search(r"\\textcolor\{black\}\{\\sqaPOS\{\d+\}Colored", shadow)
    points = texscan.scan(BODY)
    italic = BODY.index("italic}")
    assert italic in points.starts and italic + len("italic") not in points.ends  # \textit's italic corr.
    assert italic + len("italic}") in points.ends
    link = BODY.index("link text}")
    assert link in points.starts and link + len("link text}.") in points.ends  # \href's text is running text
    assert BODY.index("one &") in points.starts                          # tabular cells are text
    assert "\\ldots\\sqaPOE" not in shadow and BODY.index("next") not in points.starts  # \ldots ate the space


def test_end_markers_never_start_a_paragraph_and_start_markers_do_only_before_text():
    assert "\\protected\\def\\sqaPOE#1{\\ifhmode" in markers.PRELUDE
    assert "\\protected\\def\\sqaPOS#1{\\ifvmode\\leavevmode\\fi" in markers.PRELUDE
    shadow, _ = _shadow("\\documentclass{article}\n\\begin{document}\n\\title{T}\n\nText.\n\\end{document}\n")
    assert re.search(r"\\title\{T\}\\sqaPOE\{\d+\}", shadow)  # harmless: an end marker in vertical mode
    assert re.search(r"\n\\sqaPOS\{\d+\}Text\.\\sqaPOE\{\d+\}\n", shadow)


def test_item_markers_snap_to_word_edges_and_over_markup_only():
    doc = "\\documentclass{article}\n\\begin{document}\n\\textcolor{black}{Alpha beta gamma.} Delta.\n" \
          "\\end{document}\n"
    text_start = doc.index("\\textcolor")
    mid_word = doc.index("lpha")       # inside "Alpha": moves back to the word start
    end = doc.index("gamma") + 3        # inside "gamma": moves on to the word end (and its period)
    anchors = [{"id": "a1", "path": "main.tex", "start": text_start, "end": doc.index("gamma.") + 6},
               {"id": "a2", "path": "main.tex", "start": mid_word, "end": end}]
    shadow, inst = _shadow(doc, anchors)
    roles = {r[1:]: n for n, rs in inst.roles.items() for r in rs if r[0] == "item"}
    a1s, a1e, a2s, a2e = (roles[k] for k in [("a1", "start"), ("a1", "end"), ("a2", "start"), ("a2", "end")])
    assert a1s == a2s and a1e == a2e
    assert f"\\textcolor{{black}}{{\\sqaPOS{{{a1s}}}Alpha beta gamma.\\sqaPOE{{{a1e}}}}}" in shadow


def test_sentence_markers_are_keyed_by_line_and_utf16_column():
    doc = "\\documentclass{article}\n\\begin{document}\nÄ 😀 first. Second one.\n\\end{document}\n"
    _, inst = _shadow(doc)
    keys = sorted(r[2:] for rs in inst.roles.values() for r in rs if r[0] == "sentence")
    assert (3, 0, "start", True) in keys
    assert (3, len("Ä 😀 first.".encode("utf-16-le")) // 2, "end", False) in keys
    second = "Ä 😀 first. ".encode("utf-16-le")
    assert (3, len(second) // 2, "start", False) in keys
    assert (3, len("Ä 😀 first. Second one.".encode("utf-16-le")) // 2, "end", True) in keys


def test_unknown_macros_and_user_macros_keep_their_arguments():
    user = texscan.user_macros(["\\newcommand{\\two}[2]{#1#2}\\def\\one#1{#1}\\newtheorem{thm}{Theorem}"])
    assert user.macros == {"two": "SS", "one": "S"} and user.envs == {"thm": "o"}
    text = "\\two{a}{b} next \\mystery{x} word \\one{y} more"
    points = texscan.scan(text, user=user)
    starts = {text[i:i + 4] for i in points.starts}
    assert {"next", "more"} <= starts and "word" not in starts  # \mystery might take another argument


def test_included_body_files_get_markers_and_preamble_includes_do_not():
    main = "\\documentclass{article}\n\\input{macros}\n\\begin{document}\n\\input{sec/a}\n\\end{document}\n"
    srcs = {"main.tex": main.encode(), "macros.tex": b"Words in the preamble.\n",
            "sec/a.tex": b"Words in the body.\n"}
    inst = markers.instrument(srcs, "main.tex", [], 100)
    assert inst.sources["macros.tex"] == srcs["macros.tex"]
    assert inst.sources["sec/a.tex"].startswith(b"\\sqaPOS{")
    assert not MARK.search(inst.sources["main.tex"].decode()[len(markers.PRELUDE):])


def test_position_records_drop_markers_written_twice():
    data = b"1 1 100 200 12.0pt\n2 1 300 200 12.0pt\n2 2 300 200 12.0pt\ngarbage\n"
    assert markers.parse_records(data) == {1: (1, 100, 200, 12.0)}
