"""End-to-end guard against the real compile service (TeX Live image, infra/Dockerfile.compiler):
a tiny article with a bibliography compiles to a PDF with project-relative SyncTeX, a second
compile sends only the changed file and reports the new error with file and line, and texcount
works. Runs against ``SQA_TEST_COMPILER_URL`` or starts the ``sqa-paper-tool/compiler:local``
image (with COMPILER_SANDBOX=none: plain docker cannot run bwrap); skips when neither is available
(CI without docker)."""
# ruff: noqa: F811

from __future__ import annotations

import gzip
import json
import os
import shutil
import subprocess
import time
import urllib.request
import uuid

import pytest
from db_fixtures import app, override, temp_db  # noqa: F401
from test_projects_support import live_text, owner_with_project  # noqa: F401

from sqa_papers.builds import cite_labels, client, logparse

IMAGE = os.environ.get("SQA_TEST_COMPILER_IMAGE", "sqa-paper-tool/compiler:local")

MAIN = rb"""\documentclass{article}
\usepackage[backend=biber]{biblatex}
\addbibresource{refs.bib}
\begin{document}
\section{Intro}\label{sec:intro}
As shown by \cite{knuth}, see Section~\ref{sec:intro}.
\input{sections/a}
\printbibliography
\end{document}
"""
SECTION = b"\\subsection{More}\nSome more words.\n"
BIB = b"@book{knuth, author={Donald Knuth}, title={The TeXbook}, year={1984}, publisher={AW}}\n"


def _healthy(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/health", timeout=3) as resp:
            return json.load(resp).get("ok") is True
    except OSError:
        return False


def _start_container() -> tuple[str, str]:
    if not shutil.which("docker"):
        pytest.skip("docker not available")
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode != 0:
        pytest.skip(f"compiler image {IMAGE} not built (docker build -f infra/Dockerfile.compiler compiler)")
    name = f"sqa-compiler-test-{uuid.uuid4().hex[:8]}"
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1::8060",
                    "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                    "-e", "COMPILER_SANDBOX=none", "-e", "APP_ENV=test", IMAGE],
                   check=True, capture_output=True)
    port = subprocess.run(["docker", "port", name, "8060/tcp"], capture_output=True, text=True,
                          check=True).stdout.split(":")[-1].strip()
    return name, f"http://127.0.0.1:{port}"


@pytest.fixture(scope="module")
def compiler_url():
    url = os.environ.get("SQA_TEST_COMPILER_URL", "").rstrip("/")
    if url:
        if not _healthy(url):
            pytest.skip(f"SQA_TEST_COMPILER_URL {url} not reachable")
        yield url
        return
    name, url = _start_container()
    try:
        deadline = time.monotonic() + 60
        while not _healthy(url):
            if time.monotonic() > deadline:
                pytest.fail("compiler container did not become healthy")
            time.sleep(0.5)
        yield url
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


def test_a_real_compile_yields_pdf_synctex_and_diagnostics(compiler_url):
    pid = f"e2e-{uuid.uuid4().hex[:8]}"
    sources = {"main.tex": MAIN, "sections/a.tex": SECTION, "refs.bib": BIB}
    with override(compiler_url=compiler_url):
        result, out = client.compile(pid, "pdflatex", "main.tex", sources, 120)
        assert result["status"] == "success", result["latexmk_output"][-2000:]
        assert out["output.pdf"].startswith(b"%PDF")
        inputs = [line for line in gzip.decompress(out["output.synctex.gz"]).decode().splitlines()
                  if line.startswith("Input:")]
        assert any(line.endswith(":main.tex") for line in inputs)
        assert any(line.endswith(":sections/a.tex") for line in inputs)
        assert not any("/work" in line or "/var/lib" in line for line in inputs)
        assert cite_labels.of_build(out) == {"knuth": "[1]"}  # biblatex, from its .bbl and the PDF
        diags = logparse.parse(out["output.log"].decode(), out.get("output.blg", b"").decode() or None)
        assert logparse.counts(diags)["errors"] == 0, diags

        sources["sections/a.tex"] = b"\\subsection{More}\nBroken \\nosuchmacro here.\n"
        result, out = client.compile(pid, "pdflatex", "main.tex", sources, 120)
        diags = logparse.parse(out["output.log"].decode(), None)
        err = next(d for d in diags if d["severity"] == "error")
        assert (result["status"], err["file"], err["line"]) == ("failed", "sections/a.tex", 2)

        counts = client.wordcount(pid, "main.tex", sources)
        assert counts["words"] > 5 and {f["path"] for f in counts["per_file"]} >= {"main.tex"}


def test_the_labels_of_a_bibliography_in_an_included_chapter_are_read(compiler_url):
    sources = {"main.tex": b"\\documentclass{book}\\begin{document}\\include{ch/a}\\include{ch/refs}"
                           b"\\end{document}",
               "ch/a.tex": b"See \\cite{knuth}.", "refs.bib": BIB,
               "ch/refs.tex": b"\\bibliographystyle{alpha}\\bibliography{refs}"}
    with override(compiler_url=compiler_url):
        result, out = client.compile(f"e2e-{uuid.uuid4().hex[:8]}", "pdflatex", "main.tex", sources, 120)
    assert result["status"] == "success", result["latexmk_output"][-2000:]
    assert cite_labels.of_build(out) == {"knuth": "[Knu84]"}


def test_the_article_template_compiles_cleanly_through_the_api(app, live_text, compiler_url):
    owner, _, project = owner_with_project(app)
    with override(compiler_url=compiler_url):
        build = owner.post(f"/api/projects/{project['id']}/compile").json()
    assert build["status"] == "success", build
    assert build["counts"].get("errors") == 0, build["diagnostics"]
    assert owner.get(build["pdf_url"]).content.startswith(b"%PDF")
