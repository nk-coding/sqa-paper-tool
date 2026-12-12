"""Guards: compiling stores a numbered build with parsed diagnostics and blob artifacts (PDF with
Range, SyncTeX, log); viewers and view links may read and compile (unchanged sources return the
newest build, see test_builds_viewers_cannot_trigger_unlimited_compiles.py), strangers get 404; an
unreachable compile service becomes an ``error`` build, not a 500. The compile service itself is
faked here (see test_builds_compile_end_to_end_in_the_tex_image.py for the real one)."""
# ruff: noqa: F811

from __future__ import annotations

import gzip
from pathlib import Path

from db_fixtures import app, override, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers.builds import client

FIX = Path(__file__).parent / "fixtures" / "builds"
PDF = b"%PDF-1.5\n" + b"0" * 4000 + b"\n%%EOF\n"
SYNCTEX = gzip.compress(b"SyncTeX Version:1\nInput:1:main.tex\n")


def _fake_compile(calls: list):
    def fake(project_id, engine, main, sources, timeout):
        calls.append((project_id, engine, main, sorted(sources)))
        assert main in sources
        return ({"status": "failed", "exit_code": 12, "duration_ms": 1234, "latexmk_output": "latexmk says"},
                {"output.pdf": PDF, "output.synctex.gz": SYNCTEX,
                 "output.log": (FIX / "biblatex-biber.log").read_bytes(),
                 "output.blg": (FIX / "biblatex-biber.blg").read_bytes()})
    return fake


def test_builds_are_numbered_with_diagnostics_and_ranged_artifacts(app, live_text, monkeypatch):
    calls: list = []
    monkeypatch.setattr(client, "compile", _fake_compile(calls))
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    first = owner.post(f"/api/projects/{pid}/compile", json={})
    assert first.status_code == 200, first.text
    changed = owner.post(f"/api/projects/{pid}/files", json={"path": "notes.txt", "content": "x"})
    assert changed.status_code < 300  # identical sources would return build 1 again
    second = owner.post(f"/api/projects/{pid}/compile", json={}).json()
    assert (first.json()["number"], second["number"]) == (1, 2)
    assert calls[0][1:3] == ("pdflatex", "main.tex")
    assert second["status"] == "failed" and second["duration_ms"] == 1234
    assert second["counts"] == {"errors": 2, "warnings": 5, "badboxes": 1}
    assert any(d["file"] == "sections/a.tex" and d["line"] == 2 for d in second["diagnostics"])

    listed = owner.get(f"/api/projects/{pid}/builds").json()
    assert [b["number"] for b in listed] == [2, 1] and "diagnostics" not in listed[0]
    latest = owner.get(f"/api/projects/{pid}/builds/latest").json()
    assert latest["number"] == 2 and latest["diagnostics"] == second["diagnostics"]

    pdf = owner.get(second["pdf_url"], headers={"Range": "bytes=0-7"})
    assert pdf.status_code == 206 and pdf.content == b"%PDF-1.5"
    assert pdf.headers["content-range"] == f"bytes 0-7/{len(PDF)}"
    assert owner.get(second["pdf_url"]).content == PDF
    synctex = owner.get(second["synctex_url"])
    assert gzip.decompress(synctex.content).endswith(b"Input:1:main.tex\n")
    log = owner.get(second["log_url"]).text
    assert "===== output.blg =====" in log and "latexmk says" in log
    assert owner.get(f"/api/projects/{pid}/builds/9/output.pdf").status_code == 404


def test_view_links_may_read_and_compile_but_strangers_get_404(app, live_text, monkeypatch):
    monkeypatch.setattr(client, "compile", _fake_compile([]))
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    build = owner.post(f"/api/projects/{pid}/compile").json()
    token = share_link(owner, pid, "viewer")["token"]
    guest = TestClient(app)
    assert guest.get(build["pdf_url"], params={"share": token}).content == PDF
    assert guest.post(f"/api/projects/{pid}/compile", params={"share": token}).json()["number"] == 1
    stranger, _ = signed_in(app)
    for url in (build["pdf_url"], build["log_url"], f"/api/projects/{pid}/builds"):
        assert stranger.get(url).status_code == 404
    assert stranger.post(f"/api/projects/{pid}/compile").status_code == 404
    assert TestClient(app).get(build["pdf_url"]).status_code == 401


def test_an_unreachable_compile_service_gives_an_error_build(app, live_text):
    owner, _, project = owner_with_project(app)
    with override(compiler_url="http://127.0.0.1:9"):
        build = owner.post(f"/api/projects/{project['id']}/compile").json()
    assert build["status"] == "error" and build["pdf_url"] is None
    assert "unavailable" in build["diagnostics"][0]["message"]
    assert build["counts"]["errors"] == 1


def test_wordcount_runs_texcount_over_the_live_sources(app, live_text, monkeypatch):
    seen = {}

    def fake(project_id, main, sources, timeout=30):
        seen.update(main=main, paths=sorted(sources))
        return {"words": 3, "headers": 1, "captions": 0, "math_inline": 0, "math_display": 0,
                "per_file": [{"path": "main.tex", "words": 3}]}

    monkeypatch.setattr(client, "wordcount", fake)
    owner, _, project = owner_with_project(app)
    counts = owner.get(f"/api/projects/{project['id']}/wordcount").json()
    assert counts["words"] == 3 and seen["main"] == "main.tex"
    assert "sections/introduction.tex" in seen["paths"]
