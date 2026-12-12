"""End-to-end proof of agent parity (docs/develop/agent-parity.md, docs/agents/claude-code.md): an
agent holding ONLY a project token — like Claude Code in a VM — writes a paper through the tool
registry (REST mirror of the MCP tools) and the token-gated routes: files, a figure, literature with
its PDF, evidence (and, the paper being public, its full text), a citation with its claim, compiling,
diagnostics, the PDF and SyncTeX, a second root document as compile target and main file, review
comments, the zip, and git.

Faked: the compile service (as in the builds guards) and the paper analysis (the worker's ingest
writes the items a real PDF would give); everything else is the real stack (live documents, store,
access rules, audit)."""
# ruff: noqa: F811

from __future__ import annotations

import base64
import gzip
import io
import threading
import time
import zipfile
from urllib.parse import urlsplit

import pytest
from db_fixtures import app, signed_in, temp_db, tiny_pdf  # noqa: F401
from git_stubs import _free_port, git
from psycopg.types.json import Jsonb
from test_projects_support import live_text  # noqa: F401

from sqa_papers import db
from sqa_papers.builds import client
from sqa_papers.config import settings

SCOPES = ("read", "register", "verify", "projects:read", "projects:write", "git")
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6"
                       "kgAAAABJRU5ErkJggg==")
ARXIV = "2401.01234"
MAIN = ("\\documentclass{article}\n\\begin{document}\n\\section{Introduction}\n\\input{sections/intro}\n"
        "\\begin{figure}\\includegraphics{figures/plot.png}\\end{figure}\n\\bibliography{sqa-refs}\n"
        "\\end{document}\n")
INTRO = "Transformers replace recurrence entirely with self-attention. We build on that idea.\n"
DRAFT = "\\documentclass{article}\n\\begin{document}Short version.\\end{document}\n"
SENTENCES = ["The Transformer replaces recurrence entirely with self-attention over the input.",
             "Multi-head attention lets the model attend to several positions at once.",
             "Training is much faster than with recurrent networks."]


def _synctex(main: str) -> bytes:
    sp = lambda pt: round(pt * 65781.76)  # noqa: E731
    lines = ["SyncTeX Version:1", f"Input:1:./{main}", "Content:", "{1",
             f"[1,1:{sp(72)},{sp(72)}:{sp(400)},{sp(600)},0",
             f"(1,3:{sp(72)},{sp(100)}:{sp(400)},{sp(10)},0", f"x1,3:{sp(72)},{sp(100)}", ")",
             f"(1,5:{sp(72)},{sp(300)}:{sp(400)},{sp(10)},0", f"x1,5:{sp(72)},{sp(300)}", ")", "]", "}1"]
    return gzip.compress("\n".join(lines).encode())


@pytest.fixture
def compiler(monkeypatch) -> list[str]:
    """The fake compile service: every build succeeds with a PDF and SyncTeX; records the main files."""
    mains: list[str] = []

    def fake(project_id, engine, main, sources, timeout):
        mains.append(main)
        outputs = {"output.pdf": tiny_pdf(f"compiled {main}"), "output.synctex.gz": _synctex(main),
                   "output.log": b"This is pdfTeX\nOutput written on output.pdf (1 page).\n"}
        return {"status": "success", "exit_code": 0, "duration_ms": 5, "latexmk_output": ""}, outputs

    monkeypatch.setattr(client, "compile", fake)
    return mains


class Agent:
    """The agent's side: only the token (Authorization header), tools by name, plus plain REST."""

    def __init__(self, http, project_id: str):
        self.http, self.pid = http, project_id

    def __call__(self, name: str, expect: int = 200, **args) -> dict:
        resp = self.http.post(f"/api/v1/agent/tools/{name}", json=args)
        assert resp.status_code == expect, f"{name}: {resp.status_code} {resp.text}"
        return resp.json()

    def get(self, rel: str):
        return self.http.get(f"/api/projects/{self.pid}{rel}")


def _setup(app) -> tuple:
    """A person creates the project and a token (the only thing the agent receives)."""
    owner, user = signed_in(app)
    made = owner.post("/api/projects", json={"title": "Agent-written paper", "template": "article"})
    assert made.status_code == 201, made.text
    pid = made.json()["id"]
    created = owner.post(f"/api/projects/{pid}/tokens", json={"name": "claude-code", "scopes": list(SCOPES)})
    assert created.status_code == 201, created.text
    from fastapi.testclient import TestClient

    http = TestClient(app, headers={"Authorization": f"Bearer {created.json()['secret']}"})
    return owner, user, pid, Agent(http, pid), created.json()


def _analyse(paper_id: str) -> None:
    """What the worker's ingest writes for an analysed PDF (faked: no GROBID/Docling in tests)."""
    with db.connection() as conn:
        fid = conn.execute("SELECT current_file_id FROM papers WHERE id = %s", (paper_id,)).fetchone()[
            "current_file_id"]
        for i, text in enumerate(SENTENCES):
            conn.execute(
                "INSERT INTO items (file_id, paper_id, kind, key, ordinal, text, locator, section_key) "
                "VALUES (%s, %s, 'sentence', %s, %s, %s, %s, 'sec:1')",
                (fid, paper_id, f"s:{i + 1}", i + 1, text,
                 Jsonb({"page": 1, "rects": [[72, 100, 500, 112]]})))
        conn.execute(
            "INSERT INTO chunks (file_id, paper_id, section_key, text, page_from, page_to, item_ids) "
            "SELECT file_id, paper_id, 'sec:1', string_agg(text, ' ' ORDER BY ordinal), 1, 1, "
            "array_agg(id ORDER BY ordinal) FROM items WHERE file_id = %s GROUP BY file_id, paper_id", (fid,))
        conn.execute("UPDATE paper_files SET status = 'ready' WHERE id = %s", (fid,))
        conn.execute("UPDATE papers SET state = 'ready' WHERE id = %s", (paper_id,))


def _write_sources(agent: Agent) -> None:
    project = agent("get_project")
    assert project["manuscript"] and project["git_clone_url"].endswith(".git")
    main = agent("read_project_file", path="main.tex")
    agent("write_project_file", path="main.tex", content=MAIN, expected_sha256=main["sha256"])
    agent("write_project_file", path="sections/intro.tex", content=INTRO)
    agent("create_project_folder", path="figures")
    up = agent("upload_project_file", path="figures/plot.png", content_base64=base64.b64encode(PNG).decode())
    assert up["files"][0]["kind"] == "binary"
    files = {f["path"]: f for f in agent("list_project_files")["files"]}
    assert {"main.tex", "sections/intro.tex", "figures/plot.png"} <= set(files)
    outline = agent("project_outline")
    assert [(e["title"], e["path"]) for e in outline["entries"]] == [("Introduction", "main.tex")]


def _literature(agent: Agent) -> str:
    added = agent("register_paper", identifier=f"arXiv:{ARXIV}")
    assert added["state"] == "registered"
    pdf = base64.b64encode(tiny_pdf(f"arXiv:{ARXIV} Attention")).decode()
    uploaded = agent("upload_paper_pdf", content_base64=pdf, paper=added["ref"])
    paper_id = uploaded["paper"]["paper_id"]
    _analyse(paper_id)
    listed = agent("list_project_papers")["papers"]
    assert [(p["ref"], p["state"]) for p in listed] == [(added["ref"], "ready")]
    agent("set_paper_note", paper=added["ref"], note="Core reference for the introduction.")
    return added["ref"]


def _evidence_and_citation(agent: Agent, ref: str) -> None:
    found = agent("search_papers", query="recurrence self-attention", k=5)
    assert found["sentences"] and len(found["sentences"]) <= settings.external_max_sentences
    best = found["sentences"][0]
    assert best["address"].startswith(f"{ref}#s:") and len(best["text"]) <= settings.external_max_chars
    whole = agent("get_paper_text", paper=ref)  # an open arXiv paper: the agent may read it whole
    assert [i["text"] for i in whole["items"]] == SENTENCES and whole["next_start"] is None
    cited = agent("cite_item", path="sections/intro.tex", paper=ref, item_key=best["key"],
                  after="with self-attention.")
    text = agent("read_project_file", path="sections/intro.tex")["text"]
    assert f"\\cite{{{cited['key']}}}" in text
    claims = agent("list_project_claims")["claims"]
    assert [e["address"] for c in claims for e in c["evidence"]] == [best["address"]]


def _compile_and_inspect(agent: Agent, compiler: list[str]) -> None:
    build = agent("compile_project")["build"]
    assert build["status"] == "success" and compiler[-1] == "main.tex"
    assert agent("get_project_diagnostics")["build"]["status"] == "success"
    pdf = agent("get_project_pdf")
    assert base64.b64decode(pdf["pdf_base64"]).startswith(b"%PDF")
    where = agent("find_pdf_for_source", path="main.tex", line=3)
    assert where["found"] and where["page"] == 1
    back = agent("find_source_for_pdf", page=1, x=where["x"] + 5, y=where["y"] - 2)
    assert (back["path"], back["line"]) == ("main.tex", 3)


def _second_root(agent: Agent, compiler: list[str]) -> None:
    agent("write_project_file", path="draft.tex", content=DRAFT)
    targets = {t["path"]: t["main"] for t in agent("list_compile_targets")["targets"]}
    assert targets == {"main.tex": True, "draft.tex": False}
    assert agent("compile_project", main_path="draft.tex")["build"]["main_path"] == "draft.tex"
    assert compiler[-1] == "draft.tex"
    agent("set_project_main_file", path="draft.tex")
    targets = {t["path"]: t["main"] for t in agent("list_compile_targets")["targets"]}
    assert targets == {"main.tex": False, "draft.tex": True}


def _review(owner, agent: Agent) -> None:
    files = {f["path"]: f for f in owner.get(f"/api/projects/{agent.pid}/files").json()}
    made = owner.post(f"/api/projects/{agent.pid}/threads", json={
        "file_id": files["sections/intro.tex"]["id"], "start": 0, "end": 12, "body": "Cite the original?"})
    assert made.status_code == 201, made.text
    threads = agent("list_comments")["threads"]
    assert [t["comments"][0]["body"] for t in threads] == ["Cite the original?"]
    agent("reply_comment", thread=threads[0]["id"], body="Done: cited with its evidence.")
    agent("resolve_comment", thread=threads[0]["id"])
    assert agent("list_comments")["threads"] == []


def _no_clobbering(owner, agent: Agent) -> None:
    seen = agent("read_project_file", path="sections/intro.tex")
    replaced = owner.post(f"/api/projects/{agent.pid}/replace",
                          json={"q": "We build", "replacement": "We extend"})
    assert replaced.status_code == 200, replaced.text
    stale = agent("write_project_file", 409, path="sections/intro.tex", content="lost",
                  expected_sha256=seen["sha256"])
    assert stale["code"] == "conflict"
    assert "We extend" in agent("read_project_file", path="sections/intro.tex")["text"]


def _download(agent: Agent) -> None:
    resp = agent.get("/download.zip")
    assert resp.status_code == 200
    names = set(zipfile.ZipFile(io.BytesIO(resp.content)).namelist())
    assert {"main.tex", "draft.tex", "sections/intro.tex", "figures/plot.png", "sqa-refs.bib"} <= names


def test_an_agent_with_only_a_project_token_writes_compiles_and_reviews_a_paper(app, live_text, compiler):
    owner, _user, pid, agent, token = _setup(app)
    _write_sources(agent)
    ref = _literature(agent)
    _evidence_and_citation(agent, ref)
    _compile_and_inspect(agent, compiler)
    _second_root(agent, compiler)
    _review(owner, agent)
    _no_clobbering(owner, agent)
    _download(agent)
    with db.connection() as conn:
        tools = {r["tool"] for r in conn.execute(
            "SELECT tool FROM audit_log WHERE token_id = %s AND project_id = %s",
            (token["token"]["id"], pid))}
    assert {"upload_project_file", "upload_paper_pdf", "cite_item", "compile_project", "reply_comment",
            "project:GET /projects/{project_id}/download.zip"} <= tools


@pytest.fixture
def served(app):
    """The real app on a free port (the git CLI needs a socket)."""
    import uvicorn

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(5)


def test_the_agent_can_also_clone_and_push_with_the_same_token(app, live_text, served, tmp_path):
    _owner, user, pid, agent, token = _setup(app)
    agent("write_project_file", path="sections/intro.tex", content=INTRO)
    slug = agent("get_project")["slug"]
    parts = urlsplit(served)
    url = f"{parts.scheme}://{user['username']}:{token['secret']}@{parts.netloc}/git/{slug}.git"
    git(tmp_path, "clone", url, "work")
    work = tmp_path / "work"
    assert (work / "sections" / "intro.tex").read_text() == INTRO
    (work / "sections" / "intro.tex").write_text(INTRO + "Pushed from the VM.\n")
    (work / "figures").mkdir()
    (work / "figures" / "arch.png").write_bytes(PNG)
    git(work, "add", "-A")
    git(work, "commit", "-qm", "bulk work in the VM")
    git(work, "push", "origin", "main")
    assert agent("read_project_file", path="sections/intro.tex")["text"].endswith("Pushed from the VM.\n")
    assert "figures/arch.png" in {f["path"] for f in agent("list_project_files")["files"]}
