"""Guard: every project template is a document that compiles without errors in the TeX image (the
classes IEEEtran, acmart, llncs, beamer and scrbook come with TeX Live full), and is offered by the API.

Compiles against ``SQA_TEST_COMPILER_URL`` or the configured ``COMPILER_URL`` (the dev compiler at
:8060); skips when no compiler answers (CI without the TeX image)."""
# ruff: noqa: F811

from __future__ import annotations

import json
import os
import urllib.request
import uuid

import pytest
from db_fixtures import app, override, signed_in, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, new_project  # noqa: F401

from sqa_papers.builds import client, logparse
from sqa_papers.config import settings
from sqa_papers.projects import templates


@pytest.fixture(scope="module")
def compiler_url() -> str:
    url = (os.environ.get("SQA_TEST_COMPILER_URL") or settings.compiler_url).rstrip("/")
    try:
        with urllib.request.urlopen(f"{url}/health", timeout=3) as resp:
            if json.load(resp).get("ok") is True:
                return url
    except (OSError, ValueError):
        pass
    pytest.skip(f"no compiler at {url}")


@pytest.mark.parametrize("name", [t for t in templates.TEMPLATES if t != "empty"])
def test_the_template_compiles_without_errors(name, compiler_url):
    files = {path: text.encode() for path, text, _ in templates.files_for(name, "Über $x$ & Attention")}
    with override(compiler_url=compiler_url):
        result, out = client.compile(f"tpl-{name}-{uuid.uuid4().hex[:6]}", "pdflatex", "main.tex", files, 180)
    log = out.get("output.log", b"").decode(errors="replace")
    diags = logparse.parse(log, out.get("output.blg", b"").decode(errors="replace") or None)
    errors = [d for d in diags if d["severity"] == "error"]
    assert result["status"] == "success" and not errors, (result.get("latexmk_output", "")[-1500:], errors)
    assert out["output.pdf"].startswith(b"%PDF")


@pytest.mark.parametrize("name", templates.TEMPLATES)
def test_the_api_creates_a_project_from_the_template(app, live_text, name):
    owner, _ = signed_in(app)
    project = new_project(owner, title=f"From {name}", template=name)
    tree = files_by_path(owner, project["id"])
    if name == "empty":
        assert tree == {}
    else:
        assert {"main.tex", "sqa-refs.bib"} <= set(tree) and tree["sqa-refs.bib"]["generated"] == "sqa-refs"
