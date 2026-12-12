"""Guards: external agents drive the build loop of their project through the tool registry (MCP and
``/api/v1/agent/tools``): list the compile targets, compile (blocking, or start and poll), read a
build's status and diagnostics, its raw log in pages and its PDF bytes, the word count, and set the
main file with ``projects:write`` only. The compile service is faked."""
# ruff: noqa: F811

from __future__ import annotations

import base64
import time

import pytest
from db_fixtures import agent_client, app, temp_db  # noqa: F401
from test_projects_support import live_text, owner_with_project  # noqa: F401

from sqa_papers.builds import client
from sqa_papers.writing import agent_builds

PDF = b"%PDF-1.5\n" + b"x" * 100 + b"\n%%EOF\n"
DRAFT = "\\documentclass{article}\n\\begin{document}Short\\end{document}\n"
LOG = "This is pdfTeX\n./main.tex:3: Undefined control sequence.\n" + "filler line\n" * 50


@pytest.fixture
def faked(monkeypatch) -> list[str]:
    calls: list[str] = []

    def compile_(project_id, engine, main, sources, timeout):
        calls.append(main)
        result = {"status": "failed", "exit_code": 12, "duration_ms": 5, "latexmk_output": "latexmk"}
        return result, {"output.pdf": PDF, "output.log": LOG.encode()}

    monkeypatch.setattr(client, "compile", compile_)
    monkeypatch.setattr(client, "wordcount", lambda pid, main, srcs: {"words": 42, "main": main})
    return calls


def _tool(c, name, **args):
    return c.post(f"/api/v1/agent/tools/{name}", json=args)


def _agents(app):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    made = owner.post(f"/api/projects/{pid}/files", json={"path": "short.tex", "content": DRAFT})
    assert made.status_code < 300, made.text
    reader, _ = agent_client(app, owner, scopes=("projects:read",), project_id=pid)
    writer, _ = agent_client(app, owner, scopes=("projects:read", "projects:write"), project_id=pid)
    return owner, pid, reader, writer


def test_a_read_token_compiles_any_target_and_reads_status_diagnostics_log_and_pdf(app, live_text, faked,
                                                                                    monkeypatch):
    _, _, reader, _ = _agents(app)
    targets = _tool(reader, "list_compile_targets").json()["targets"]
    assert targets == [{"path": "main.tex", "main": True}, {"path": "short.tex", "main": False}]
    built = _tool(reader, "compile_project").json()["build"]
    assert built["status"] == "failed" and built["main_path"] == "main.tex"
    assert any(d["line"] == 3 for d in built["diagnostics"])
    short = _tool(reader, "compile_project", main_path="short.tex").json()["build"]
    assert short["main_path"] == "short.tex" and faked == ["main.tex", "short.tex"]

    latest = _tool(reader, "get_project_build").json()["build"]
    assert latest["number"] == built["number"]  # the main file's newest, not the newer target build
    of_short = _tool(reader, "get_project_build", main_path="short.tex").json()["build"]
    assert of_short["number"] == short["number"]
    diags = _tool(reader, "get_project_diagnostics", main_path="short.tex").json()
    assert diags["build"]["number"] == short["number"] and diags["diagnostics"]

    monkeypatch.setattr(agent_builds, "MAX_LOG_CHARS", 100)
    first = _tool(reader, "get_project_build_log").json()
    assert first["text"].startswith("This is pdfTeX") and len(first["text"]) == 100
    rest = _tool(reader, "get_project_build_log", offset=first["next_offset"]).json()
    assert rest["offset"] == 100
    pdf = _tool(reader, "get_project_pdf", number=short["number"]).json()
    assert base64.b64decode(pdf["pdf_base64"]) == PDF and pdf["size"] == len(PDF)
    words = _tool(reader, "get_project_word_count", main_path="short.tex").json()["word_count"]
    assert words["main"] == "short.tex"


def test_a_compile_can_be_started_and_polled(app, live_text, faked):
    owner, pid, reader, _ = _agents(app)
    owner.post(f"/api/projects/{pid}/files", json={"path": "n.txt", "content": "changed"})
    started = _tool(reader, "compile_project", wait=False).json()["build"]
    assert started["status"] in ("running", "failed")
    deadline = time.monotonic() + 10
    poll = {"number": started["number"]}
    while (b := _tool(reader, "get_project_build", **poll).json()["build"])["status"] == "running":
        assert time.monotonic() < deadline
        time.sleep(0.1)
    assert b["status"] == "failed" and b["pdf_url"]


def test_refusals_come_back_as_tool_errors(app, live_text, faked):
    _, _, reader, writer = _agents(app)
    bad = _tool(reader, "compile_project", main_path="../etc.tex")
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_main_file"
    assert _tool(reader, "get_project_pdf").json()["code"] == "not_found"  # nothing built yet
    assert _tool(reader, "set_project_main_file", path="short.tex").status_code == 403
    notroot = _tool(writer, "set_project_main_file", path="sqa-refs.bib")
    assert notroot.status_code == 422 and notroot.json()["code"] == "not_a_root_document"


def test_a_write_token_sets_the_main_file(app, live_text, faked):
    owner, pid, _, writer = _agents(app)
    done = _tool(writer, "set_project_main_file", path="short.tex")
    assert done.status_code == 200 and done.json()["main_path"] == "short.tex"
    assert owner.get(f"/api/projects/{pid}").json()["main_path"] == "short.tex"
    targets = _tool(writer, "list_compile_targets").json()["targets"]
    assert targets[0] == {"path": "short.tex", "main": True}
