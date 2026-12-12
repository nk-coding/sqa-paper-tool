"""End-to-end guard against the real compile service (TeX Live image): a small document with microtype,
a list, a footnote and a claim inside ``\\textcolor{black}{…}`` (where SyncTeX files the text under the
argument's closing line) gets a position build whose layout equals the real build's, and the claim's
start and end land on its first and last word in the real PDF. pdfLaTeX and XeLaTeX. Uses the image of
``SQA_TEST_COMPILER_IMAGE`` (default ``sqa-paper-tool/compiler:local``) or ``SQA_TEST_COMPILER_URL``
like test_builds_compile_end_to_end_in_the_tex_image.py and skips without docker or with an image that
predates position builds."""
# ruff: noqa: F811

from __future__ import annotations

import pytest
from db_fixtures import app, override, temp_db  # noqa: F401
from test_builds_compile_end_to_end_in_the_tex_image import compiler_url  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401

from sqa_papers import blobs, db, pdf
from sqa_papers.builds import positions, service

CLAIM = "Such advantage was also mentioned by practitioners during our interviews."
MAIN = r"""\documentclass{article}
\usepackage[T1]{fontenc}
\usepackage{xcolor}
\usepackage{microtype}
\begin{document}
\section{Results}\label{sec:results}
We found that the generated rationale covers more aspects than the experts' rationale did.
Tables, Values and Ways of working were compared with $n = 12$ participants.\footnote{All of them
were architects.}
\textcolor{black}{Thus, an additional value of ``Helpful'' arguments is to complement the rationale.
""" + CLAIM + r"""
For instance, P2 noted that ``\textit{Compared to practitioners, LLMs analyse more}''.}
\begin{itemize}
\item We constructed a dataset of decisions.
\item The posts, issues and emails were labelled twice.
\end{itemize}
Words after the list end the section.
\end{document}
"""


def _project(owner, pid: str) -> str:
    main = files_by_path(owner, pid)["main.tex"]["id"]
    assert owner.post(f"/api/projects/{pid}/files/upload", data={"path": "main.tex"},
                      files={"file": ("main.tex", MAIN.encode())}).status_code < 300
    start = MAIN.index(CLAIM)
    made = owner.post(f"/api/projects/{pid}/claims", json={"file_id": main, "start": start,
                                                          "end": start + len(CLAIM)})
    assert made.status_code == 201, made.text
    return made.json()["anchor"]["id"]


def _word(data: bytes, page: int, text: str) -> tuple:
    with pdf.open_pdf(data) as doc:
        return next(box for box, word in doc.page(page).chars().words if word == text)


@pytest.mark.parametrize("engine", ["pdflatex", "xelatex"])
def test_a_claim_in_a_macro_argument_gets_exact_positions(app, live_text, compiler_url, monkeypatch, engine):
    monkeypatch.setattr(positions, "DEBOUNCE", 0)
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    owner.patch(f"/api/projects/{pid}", json={"engine": engine})
    anchor = _project(owner, pid)
    with override(compiler_url=compiler_url):
        build = owner.post(f"/api/projects/{pid}/compile").json()
        assert build["status"] == "success", build["diagnostics"]
        assert positions.run_due() == 1
    body = owner.get(build["positions_url"]).json()
    if body["status"] == "unavailable" and "no position records" in body.get("reason", ""):
        pytest.skip("the compiler image predates position builds; rebuild it (infra/Dockerfile.compiler)")
    assert body["status"] == "ready", body
    with db.connection() as conn:
        real = blobs.path_for(service.get(conn, pid, build["number"])["pdf_sha256"]).read_bytes()
    start, end = body["items"][anchor]["start"], body["items"][anchor]["end"]
    first, last = _word(real, start["page"], "Such"), _word(real, end["page"], "interviews.")
    assert start["x"] == pytest.approx(first[0], abs=0.3) and end["x"] == pytest.approx(last[2], abs=0.3)
    assert first[1] < start["y"] <= first[3] and last[1] < end["y"] <= last[3]
    assert 10 < start["h"] < 16
    line = MAIN[:MAIN.index(CLAIM)].count("\n") + 1
    edges = {s["side"]: s["pos"] for s in body["sentences"] if s["line"] == line and s["edge"]}
    assert edges == {"start": start, "end": end}
