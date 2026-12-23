"""Guard: *Import project* takes an ordinary LaTeX ZIP (Overleaf's download, a zipped folder) next to our
own archives: it finds the main document and the engine, turns older encodings into UTF-8 text, leaves out
what the project cannot hold and says so, and puts a ``sqa-refs.bib`` of ours back into Literature."""
# ruff: noqa: F811  (fixtures are imported and used as arguments)

import io
import zipfile

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from test_projects_support import live_text  # noqa: F401

from sqa_papers import db, worker
from sqa_papers.projects import latex_sources, store
from sqa_papers.projects.archive import service

DOC = "\\documentclass{article}\n%s\n\\begin{document}\n%s\n\\end{document}\n"


@pytest.fixture
def client(app, live_text):
    return signed_in(app)[0]


def _zip(files: dict[str, str | bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        for path, data in files.items():
            zf.writestr(path, data)
    return out.getvalue()


def _import(client, files: dict[str, str | bytes], name: str = "My_Paper.zip") -> dict:
    started = client.post("/api/projects/import", params={"name": name}, content=_zip(files))
    assert started.status_code == 202, started.text
    assert worker.run_one([service.IMPORT])
    assert list(service.imports_dir().iterdir()) == []
    return client.get(f"/api/projects/imports/{started.json()['id']}").json()


def _text(project_id: str, path: str) -> str:
    with db.connection() as conn:
        return store.read_raw(conn, store.get_file_by_path(conn, project_id, path)).decode()


def test_an_overleaf_download_becomes_a_project_with_its_main_file_and_engine(client):
    done = _import(client, {
        "cover-letter.tex": DOC % ("", "Dear editor"),
        "paper.tex": DOC % ("\\usepackage{setup}", "\\input{sections/intro}\\bibliography{refs}"),
        "setup.sty": "\\RequirePackage{fontspec}\n",
        "sections/intro.tex": "Hello \\cite{a}.\n",
        "figures/plot.png": b"\x89PNG\r\n\x1a\n\x00",
        "refs.bib": "@article{a, title={A Study}, year=2001}\n@online{b, title={Site}, url={https://x.org}}\n",
    })
    report = done["report"]
    assert done["status"] == "done" and report["kind"] == "latex" and report["files"] == 6
    assert report["project"]["title"] == "My Paper"
    assert (report["main"], report["engine"], report["engine_from"]) == ("paper.tex", "xelatex", "package")
    assert report["documents"] == ["paper.tex", "cover-letter.tex"]
    assert [(b["path"], b["papers"]) for b in report["bibs"]] == [("refs.bib", 1)]
    project = client.get(f"/api/projects/{report['project']['id']}").json()
    assert (project["main_path"], project["engine"], project["role"]) == ("paper.tex", "xelatex", "owner")


def test_an_older_encoding_becomes_utf8_text_with_its_declaration(client):
    source = DOC % ("\\usepackage[latin1]{inputenc}", "Prüfung")
    report = _import(client, {"main.tex": source.encode("latin-1"), "logo.eps": b"\xff\xfe\x01"})["report"]
    assert report["converted"] == ["main.tex"]
    assert _text(report["project"]["id"], "main.tex") == source.replace("[latin1]", "[utf8]")


def test_what_a_project_cannot_hold_stays_out_and_is_named(client):
    report = _import(client, {
        "p/main.tex": DOC % ("", "x"), "p/-v.tex": "x", "p/.git/config": "[core]", "p/.sqa/claims.json": "{}",
        "p/latexmkrc": "$pdf_mode = 4;\n", "__MACOSX/p/._main.tex": "junk",
    })["report"]
    assert {(s["path"], s["reason"]) for s in report["skipped"]} == {
        ("p/-v.tex", "name"), (".git", "git"), (".sqa/claims.json", "own")}
    assert report["main"] == "main.tex" and report["engine"] == "lualatex"
    assert report["notes"] == ["latexmkrc"]


def test_our_own_bibliography_returns_to_literature_under_its_keys(client):
    bib = "@article{k1, title={{BERT} Works}, year=2001}\n@online{site, title={Site}, url={https://x.org}}\n"
    main = DOC % ("", "\\cite{k1}\\bibliography{sqa-refs}")
    report = _import(client, {"main.tex": main, "sqa-refs.bib": bib})
    report = report["report"]
    assert report["literature"] == 2 and report["bibs"] == []
    written = _text(report["project"]["id"], "sqa-refs.bib")
    assert "@article{k1," in written and "{{BERT} Works}" in written and "@online{site," in written


@pytest.mark.parametrize(("files", "why"), [
    ({"notes.docx": b"x"}, "neither a project archive nor a LaTeX project"),
    ({"../main.tex": "x"}, "invalid path segment"),
])
def test_other_and_hostile_zips_are_refused_and_leave_nothing(client, files, why):
    done = _import(client, files)
    assert done["status"] == "failed" and why in done["problems"][0]
    assert client.get("/api/projects").json() == []


@pytest.mark.parametrize(("texts", "main", "engine"), [
    ({"a.tex": DOC % ("", ""), "main.tex": DOC % ("", "")}, "main.tex", ("pdflatex", "default")),
    ({"ch.tex": "\\documentclass[book]{subfiles}\n\\begin{document}\n" + "x" * 99,
      "book.tex": DOC % ("", "")},
     "book.tex", ("pdflatex", "default")),
    ({"x.tex": DOC % ("", ""), "y.tex": DOC % ("", ""), "s/one.tex": "% !TeX root = ../y.tex\n"}, "y.tex",
     ("pdflatex", "default")),
    ({"main.tex": "% !TEX program = lualatex\n" + DOC % ("\\usepackage{fontspec}", "")}, "main.tex",
     ("lualatex", "magic")),
    ({"main.tex": DOC % ("\\ifxetex\\usepackage{fontspec}\\fi", "")}, "main.tex", ("pdflatex", "default")),
    ({"main.tex": DOC % ("%\\usepackage{fontspec}", "")}, "main.tex", ("pdflatex", "default")),
    ({"main.tex": DOC % ("", ""), ".latexmkrc": "$pdflatex = 'xelatex %O %S';"}, "main.tex",
     ("xelatex", "latexmkrc")),
])
def test_the_main_document_and_engine_are_read_from_the_sources(texts, main, engine):
    documents = latex_sources.documents(texts, set(texts))
    assert documents[0] == main
    assert latex_sources.engine(main, texts, set(texts)) == engine


def test_a_main_file_in_a_folder_with_paths_of_its_own_is_pointed_out(client):
    main = DOC % ("", "\\input{body}")
    report = _import(client, {"README.md": "x", "tex/main.tex": main, "tex/body.tex": "x"})
    assert report["report"]["main"] == "tex/main.tex" and report["report"]["notes"] == ["nested_main"]
