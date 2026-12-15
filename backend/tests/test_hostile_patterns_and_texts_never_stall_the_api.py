"""Guard: no pattern or text a member, guest or token supplies makes a regular expression run away.

The API is one process and Python's ``re`` holds the GIL for a whole match, so one catastrophic match
stalls every request of every project, the health check included. Each case runs a fixed function on its
worst-case input (past the size where the old expression took seconds to hours) in a child process and
must finish well within a second; a regression fails here (the child is killed) instead of hanging the
suite. Before the fixes: search path globs went through ``glob.translate`` into ``re`` (12 wildcards on a
24-character name: 0.36 s, ×10 per 4 more characters); the chat's ``search_project`` compiled the query
with ``re`` (``(\\w+\\s?)+§`` doubles per character); an artefact's srcdoc looked for a doctype behind
``(?:<!--.*?-->\\s*)*`` (exponential in leading ``<!---->``); and three source expressions were quadratic
(arXiv mention in a BibTeX field, CSS ``url(`` + spaces, a Markdown heading line full of ``# ``). A sweep
found more of the same shapes on text members write: whitespace runs after ``\\section``, ``\\caption``,
``\\usepackage``, ``\\newcommand`` (``\\s*X?\\s*``), a commit's co-author trailer, a 500 kB report
exported (``*emphasis*``, ``[Source …``, spaces before a citation) and a GROBID arXiv idno."""

import subprocess
import sys
import textwrap

import pytest

LIMIT = 1.0  # seconds for the timed call
KILL_AFTER = 20  # seconds for the whole child (imports included)

CASES = {
    "an include/exclude glob with many wildcards against a long file name": """
        from sqa_papers.projects import search
        keep = search.path_filter("*a" * 15 + "b", "*a" * 15 + "c")
        names = ["a" * 60 + ".tex", "sections/" + "a" * 200, "a/" * 40 + "a" * 60]
        start()
        assert not any(keep(n) for n in names)
    """,
    "the chat's grep with a nested quantifier over a long line": """
        from sqa_papers.access.common import AccessError
        from sqa_papers.writing import agent
        line = " ".join(["We evaluate it on two datasets"] * 40)
        agent.P.files = lambda conn, pid, kind: [{"id": 1, "path": "main.tex"}]
        agent.P.read_text = lambda conn, fid: line + "\\n"
        start()
        try:
            agent.search(None, "p", r"(\\w+\\s?)+§")
        except AccessError as exc:
            assert exc.code == "pattern_too_slow", exc.code
    """,
    "an html artefact opening with many empty comments and no doctype": """
        from sqa_papers.sources import artefacts
        page = "<!---->" * 5000 + "<p>x</p>"
        start()
        assert artefacts.srcdoc(page).endswith(page)
    """,
    "a 5 MB BibTeX field full of arxiv": """
        from sqa_papers import bibtex
        start()
        for field in ("arxiv" * 1_000_000, "arXiv" + " " * 5_000_000 + "x", "abs/" + "a" * 5_000_000):
            assert bibtex.identifier_for({"journal": field}) is None
    """,
    "an html page whose style says url( and then only spaces": """
        from sqa_papers.sources.resolve import html
        page = '<html><body><p style="url(' + " " * 300_000 + '">x</p></body></html>'
        start()
        html.extract(page)
    """,
    "a markdown heading line of 300 kB": """
        from sqa_papers.sources import extract
        start()
        extract.markdown_blocks("# " + "# " * 150_000 + "a")
        extract.markdown_blocks("# a" + " " * 300_000 + "b")
    """,
    "a tex file with long whitespace runs after section, caption, usepackage and newcommand": """
        from sqa_papers.builds import texscan
        from sqa_papers.writing import citing, latex, outline
        names = ("section", "caption", "usepackage", "newcommand")
        runs = {c: "\\\\" + c + " " * 300_000 + "x" for c in names}
        start()
        outline.outline({"main.tex": runs["section"]}, "main.tex")
        latex.float_parts(runs["caption"])
        citing.loads_csquotes(runs["usepackage"])
        texscan.user_macros([runs["newcommand"]])
        latex.strip_cites("a" + " " * 300_000 + "b")
    """,
    "a commit message with a co-author trailer full of spaces": """
        from sqa_papers.gitrepo import history
        body = "Co-authored-by: A" + " " * 100_000 + "x\\nCo-authored-by: B  <b@x>  "
        start()
        names = [history._trailer_name(m.group(1)) for m in history._TRAILER_RE.finditer(body)]
        assert names[1] == "B", names
    """,
    "a 500 kB report exported as markdown and LaTeX": """
        from sqa_papers.chat import citations, export
        start()
        export.markdown("[Source x" * 55_000, [])
        export.latex_zip("*a " * 160_000, [], {})
        export.latex_zip("a" + " " * 500_000 + "b", [], {})
        citations.rewrite(" " * 500_000 + "x", lambda n: n)
    """,
    "a GROBID arXiv idno of one long word": """
        from sqa_papers.ingest import grobid
        start()
        assert grobid._clean_arxiv("a" * 300_000) is None
    """,
}

CHILD = """
import time
_t0 = None
def start():
    global _t0
    _t0 = time.perf_counter()
{body}
print(round(time.perf_counter() - _t0, 3))
"""


@pytest.mark.parametrize("case", list(CASES))
def test_a_hostile_input_finishes_within_a_second(case):
    code = CHILD.format(body=textwrap.dedent(CASES[case]))
    try:
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                              timeout=KILL_AFTER)
    except subprocess.TimeoutExpired:
        pytest.fail(f"{case}: still running after {KILL_AFTER} s")
    assert done.returncode == 0, done.stderr[-2000:]
    elapsed = float(done.stdout.split()[-1])
    assert elapsed < LIMIT, f"{case}: {elapsed} s"
