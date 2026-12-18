"""Guard for the TeX image's package coverage (infra/Dockerfile.compiler, docs/develop/compile.md):
every document under ``fixtures/tex-coverage/`` (the publisher classes and popular packages computer
scientists use) compiles without errors with each engine its first line names
(``% engines: pdflatex xelatex``). A document whose second line reads ``% expect-error: <text>``
must fail, with ``<text>`` in its log. Each further ``% expect-text: <text>`` line names text the
PDF must contain (a glossary or nomenclature that only appears when latexmk ran makeindex through
the service's own rules, compiler/latexmkrc; minted's highlighted code), each ``% expect-log: <text>``
text the log must contain (a shell command refused: shell escape is restricted to latexminted).
``refs.bib`` is added to every document.

Runs against ``SQA_TEST_COMPILER_URL`` (a sandboxed service, so lualatex runs) or starts the
``SQA_TEST_COMPILER_IMAGE`` image (default ``sqa-paper-tool/compiler:local``) with
COMPILER_SANDBOX=none and lualatex allowed; skips without docker or the image (CI)."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import pytest
from db_fixtures import override
from test_builds_compile_end_to_end_in_the_tex_image import IMAGE, _healthy

from sqa_papers import pdf
from sqa_papers.builds import client, logparse

FIXTURES = Path(__file__).parent / "fixtures" / "tex-coverage"
BIB = (FIXTURES / "refs.bib").read_bytes()


def _header(doc: Path) -> tuple[list[str], str | None, list[str], list[str]]:
    """Engines, the expected error (or None), the texts the PDF and the log must contain."""
    lines = (doc / "main.tex").read_text().splitlines()
    engines = lines[0].removeprefix("% engines:").split()
    marks: dict[str, list[str]] = {"% expect-error:": [], "% expect-text:": [], "% expect-log:": []}
    for line in lines[1:]:
        if not line.startswith("%"):
            break
        for marker, found in marks.items():
            if line.startswith(marker):
                found.append(line.removeprefix(marker).strip())
    errors = marks["% expect-error:"]
    return engines, (errors[0] if errors else None), marks["% expect-text:"], marks["% expect-log:"]


CASES = [(doc.name, engine) for doc in sorted(p for p in FIXTURES.iterdir() if p.is_dir())
         for engine in _header(doc)[0]]


def _files(doc: Path) -> dict[str, bytes]:
    files = {p.relative_to(doc).as_posix(): p.read_bytes() for p in doc.rglob("*") if p.is_file()}
    return {**files, "refs.bib": BIB}


@pytest.fixture(scope="module")
def compiler_url():
    url = os.environ.get("SQA_TEST_COMPILER_URL", "").rstrip("/")
    if url:
        if not _healthy(url):
            pytest.skip(f"SQA_TEST_COMPILER_URL {url} not reachable")
        yield url
        return
    if not shutil.which("docker"):
        pytest.skip("docker not available")
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode != 0:
        pytest.skip(f"compiler image {IMAGE} not built (docker build -f infra/Dockerfile.compiler compiler)")
    name = f"sqa-compiler-coverage-{uuid.uuid4().hex[:8]}"
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1::8060",
                    "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                    "-e", "COMPILER_SANDBOX=none", "-e", "APP_ENV=test",
                    "-e", "COMPILER_ALLOW_LUALATEX_UNSANDBOXED=1", IMAGE],
                   check=True, capture_output=True)
    try:
        port = subprocess.run(["docker", "port", name, "8060/tcp"], capture_output=True, text=True,
                              check=True).stdout.split(":")[-1].strip()
        url, deadline = f"http://127.0.0.1:{port}", time.monotonic() + 60
        while not _healthy(url):
            if time.monotonic() > deadline:
                pytest.fail("compiler container did not become healthy")
            time.sleep(0.5)
        yield url
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)


@pytest.mark.parametrize(("doc", "engine"), CASES)
def test_the_coverage_document_compiles(doc, engine, compiler_url):
    _, expect, texts, logs = _header(FIXTURES / doc)
    with override(compiler_url=compiler_url):
        result, out = client.compile(f"cov-{doc}-{uuid.uuid4().hex[:6]}", engine, "main.tex",
                                     _files(FIXTURES / doc), 300)
    log = out.get("output.log", b"").decode(errors="replace")
    errors = [d for d in logparse.parse(log, out.get("output.blg", b"").decode(errors="replace") or None)
              if d["severity"] == "error"]
    if expect:
        assert result["status"] != "success" and errors and expect in log.replace("\n", ""), errors
        return
    assert result["status"] == "success" and not errors, (result.get("latexmk_output", "")[-1500:], errors)
    assert out["output.pdf"].startswith(b"%PDF")
    missing_log = [text for text in logs if text not in log.replace("\n", "")]
    assert not missing_log, f"{doc}: the log lacks {missing_log}"
    if texts:
        with pdf.open_pdf(out["output.pdf"]) as document:
            shown = " ".join(page.text() for page in document.pages())
        missing = [text for text in texts if text not in shown]
        assert not missing, f"{doc}: the PDF lacks {missing}"
