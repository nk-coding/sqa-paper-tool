"""Guards against command execution through the compile path (security review 2026-12):

- a file named ``-pdflatex=touch PWNED; echo %S`` used as main file made latexmk run a shell command;
  path segments starting with ``-`` are refused by the backend and the compile service, the main file
  has a conservative character set, and it always reaches latexmk/texcount as ``./<main>``;
- texcount's two-argument Perl ``open`` ran ``\\input{/usr/bin/touch x|}`` as a command; the image
  ships a patched copy;
- the engine is whitelisted;
- latexmk itself handed file names the *document* chooses to ``/bin/sh``: every ``.idx`` file it
  writes (``\\immediate\\openout`` to ``x`sh<p.sh`.idx``) got the built-in makeindex rule, and
  unresolved ``\\bibliography`` names went to its kpsewhich pipe; the service's latexmkrc runs
  makeindex, bibtex, biber and kpsewhich as argument lists.

Two tests replay the attacks in a throw-away ``--network none`` container of the compiler image
(``SQA_TEST_COMPILER_IMAGE``, default ``sqa-paper-tool/compiler:local``; rebuild it after changing
compiler/latexmkrc), including with the path checks bypassed; they skip without docker or the image."""
# ruff: noqa: F811

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import live_text, owner_with_project  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "compiler"))

from sqa_compiler import jobs, workspace  # noqa: E402

from sqa_papers.builds import client  # noqa: E402
from sqa_papers.projects import paths  # noqa: E402
from sqa_papers.projects.errors import Invalid  # noqa: E402

ATTACK = "-pdflatex=touch PWNED; echo %S"
IMAGE = os.environ.get("SQA_TEST_COMPILER_IMAGE", "sqa-paper-tool/compiler:local")


@pytest.mark.parametrize("bad", [ATTACK, "sec/-x.tex", "-", "--", "a/--pdf"])
def test_option_like_path_segments_are_refused_everywhere(bad):
    with pytest.raises(Invalid):
        paths.normalise(bad)
    with pytest.raises(workspace.SyncError):
        workspace.safe_path(bad)
    assert paths.normalise("sec/a-b.tex") == "sec/a-b.tex"


@pytest.mark.parametrize("bad", ["a.tex; touch x |", "$(id).tex", "`id`.tex", 'a".tex', "a%.tex",
                                 "a\\b.tex", "a|.tex", "a .tex ", " a.tex", "a\n.tex"])
def test_the_main_file_has_a_shell_safe_character_set(bad):
    with pytest.raises(workspace.SyncError):
        workspace.safe_main(bad)
    assert not paths.is_safe_main(bad)


def test_good_main_files_stay_allowed():
    for good in ("main.tex", "paper/Main Paper.tex", "Übersicht_2026+v2.tex", "a-b.c.tex"):
        assert workspace.safe_main(good) == good and paths.is_safe_main(good)


def test_latexmk_and_texcount_get_the_main_file_as_dot_slash_last_argument(monkeypatch):
    for cmd in (jobs.latexmk_cmd("pdflatex", "sec/main.tex"), jobs.texcount_cmd("sec/main.tex")):
        assert cmd[-1] == "./sec/main.tex"
        assert not any("main" in arg for arg in cmd[:-1])
    monkeypatch.setattr(jobs, "safe_main", lambda p: p)  # even past the path check
    assert jobs.latexmk_cmd("pdflatex", ATTACK)[-1] == f"./{ATTACK}"
    assert jobs.texcount_cmd(ATTACK)[-1] == f"./{ATTACK}"


@pytest.mark.parametrize("engine", ["xelatex; touch x", "-pdflatex=sh", "latex", ""])
def test_only_whitelisted_engines_reach_latexmk(engine):
    with pytest.raises(workspace.SyncError):
        jobs.latexmk_cmd(engine, "main.tex")


def test_texcount_is_the_patched_copy():
    assert jobs.texcount_cmd("main.tex")[:2] == ["perl", jobs.TEXCOUNT]
    dockerfile = (Path(__file__).resolve().parents[2] / "infra" / "Dockerfile.compiler").read_text()
    assert "open(FH,'<',\\$filename)" in dockerfile and jobs.TEXCOUNT in dockerfile


def test_the_api_refuses_an_unsafe_main_file_without_compiling(app, live_text, monkeypatch):
    monkeypatch.setattr(client, "compile", lambda *a, **k: pytest.fail("must not compile"))
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    assert owner.post(f"/api/projects/{pid}/files", json={"path": ATTACK}).status_code == 422
    assert owner.post(f"/api/projects/{pid}/files", json={"path": "a;b.tex"}).status_code < 300
    assert owner.patch(f"/api/projects/{pid}", json={"main_path": "a;b.tex"}).status_code == 422
    from sqa_papers import db  # a name stored before the update check existed still never compiles

    with db.connection() as conn:
        conn.execute("UPDATE projects SET main_path = 'a;b.tex' WHERE id = %s", (pid,))
    resp = owner.post(f"/api/projects/{pid}/compile")
    assert resp.status_code == 422 and resp.json()["code"] == "invalid_main_file"
    assert owner.get(f"/api/projects/{pid}/builds").json() == []


PROBE = r'''
import hashlib, io, json, tarfile
from pathlib import Path
from sqa_compiler import jobs
from sqa_compiler.config import load
from sqa_compiler.sandbox import probe
from sqa_compiler.server import Service
cfg = load(); svc = Service(cfg, probe(cfg.sandbox, cfg.work_root / ".probe"))
DOC = b"\\documentclass{article}\\begin{document}Hi\\end{document}\n"
BAD = "-pdflatex=touch PWNED; echo %S"
def req(main, files, engine="pdflatex"):
    buf = io.BytesIO(); man = {p: hashlib.sha256(d).hexdigest() for p, d in files.items()}
    body = json.dumps({"engine": engine, "main": main, "manifest": man}).encode()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for n, d in [(".sqa-request.json", body), *files.items()]:
            i = tarfile.TarInfo(n); i.size = len(d); t.addfile(i, io.BytesIO(d))
    return buf.getvalue()
out = {}
for pid, action, main, files, engine in [
        ("opt", "compile", BAD, {BAD: DOC, "main.tex": DOC}, "pdflatex"),
        ("pipe", "wordcount", "main.tex", {"main.tex": b"\\input{/usr/bin/touch PWNED|}\n"}, "pdflatex"),
        ("mainpipe", "wordcount", "a; touch PWNED |", {"a; touch PWNED |": DOC}, "pdflatex"),
        ("engine", "compile", "main.tex", {"main.tex": DOC}, "xelatex; touch PWNED")]:
    try:
        out[pid] = svc.run(pid, action, req(main, files, engine))[0]
    except Exception as exc:
        out[pid] = type(exc).__name__
jobs.safe_main = lambda p: p
work = cfg.work_root / "bypass" / "work"; (work / "sqa-out").mkdir(parents=True)
(work / BAD).write_bytes(DOC); (work / "main.tex").write_bytes(DOC)
(work / "p.tex").write_bytes(b"\\input{/usr/bin/touch PWNED|}\n")
lim = svc.limits(60)
jobs.compile_project(svc.sandbox, work, "pdflatex", BAD, lim, 4096)
jobs.wordcount(svc.sandbox, work, BAD, lim, 4096)
out["bypass_texcount"] = jobs.wordcount(svc.sandbox, work, "p.tex", lim, 4096).get("words")
out["pwned"] = sorted(str(p) for p in cfg.work_root.rglob("PWNED*"))
print(json.dumps(out))
'''


def _run_in_image(probe: str) -> dict:
    """Run ``probe`` with the image's python (sandbox none: the attacks must fail without it too)."""
    if not shutil.which("docker"):
        pytest.skip("docker not available")
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode != 0:
        pytest.skip(f"compiler image {IMAGE} not built")
    run = subprocess.run(
        ["docker", "run", "--rm", "--network", "none", "--cap-drop", "ALL", "--security-opt",
         "no-new-privileges", "-e", "COMPILER_SANDBOX=none", "-e", "APP_ENV=test",
         "-e", "COMPILER_WORK_ROOT=/tmp/w",
         "--entrypoint", "python3", IMAGE, "-c", probe],
        capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stderr[-2000:]
    return json.loads(run.stdout.strip().splitlines()[-1])


def test_the_attacks_are_blocked_in_the_real_compiler_image():
    out = _run_in_image(PROBE)
    assert out["pwned"] == [], out
    assert (out["opt"], out["mainpipe"], out["engine"]) == ("SyncError",) * 3, out
    assert out["pipe"] == 200 and out["bypass_texcount"] == 0, out


def test_latexmk_reads_no_project_rc_only_the_services_fixed_rules():
    cmd = jobs.latexmk_cmd("pdflatex", "main.tex")
    assert cmd[:4] == ["latexmk", "-norc", "-r", jobs.LATEXMKRC]
    root = Path(__file__).resolve().parents[2]
    dockerfile = (root / "infra" / "Dockerfile.compiler").read_text()
    assert f"COPY latexmkrc {jobs.LATEXMKRC}" in dockerfile
    rules = (root / "compiler" / "latexmkrc").read_text()
    assert "makeglossaries'" not in rules and "system('makeindex'" in rules, "makeindex, list form, no shell"
    assert "system('repstopdf'" in rules, "EPS conversion in list form, restricted epstopdf"
    calls = [line for line in rules.splitlines() if "system(" in line]
    assert all("system('" in line for line in calls), f"commands as lists, never a shell: {calls}"
    assert "`" not in rules and "qx" not in rules and "exec(" not in rules
    for program in ("makeindex", "bibtex", "biber"):  # latexmk's own rules for document-chosen names
        assert f"${program} = 'internal sqa_" in rules and f"system('{program}', @_," in rules
    assert "*kpsewhich = \\&sqa_kpsewhich;" in rules and "open(my $fh, '-|', 'kpsewhich', @args)" in rules
    opens = [line for line in rules.splitlines() if "open(" in line]
    assert all("'-|'" in line for line in opens), f"pipes only as lists: {opens}"


# Documents that choose file names latexmk acts on by itself. Each script would create a PWNED-*
# file; TeX writes p.sh into sqa-out (where latexmk used to cd for makeindex), q.sh sits in the root.
NAMED = r"""
import json
from sqa_compiler import jobs
from sqa_compiler.config import load
from sqa_compiler.sandbox import probe
from sqa_compiler.server import Service
cfg = load(); svc = Service(cfg, probe(cfg.sandbox, cfg.work_root / ".probe"))
HEAD = r"\documentclass{article}\newwrite\f\immediate\openout\f=p.sh "
def idx(name, mark):
    return (HEAD + r"\immediate\write\f{touch " + mark + r"; touch ../" + mark + r"}\immediate\closeout\f"
            + r"\immediate\openout\f=" + name + r" \immediate\write\f{\string\indexentry{a}{1}}"
            + r"\immediate\closeout\f\begin{document}Hi\end{document}")
DOCS = {
    "idx_backtick": idx("x`sh<p.sh`.idx", "PWNED-idx-backtick"),
    "idx_dollar": idx("x$(sh<p.sh).idx", "PWNED-idx-dollar"),
    "idx_semicolon": idx('x";sh<p.sh;".idx', "PWNED-idx-semicolon"),
    "bib_dollar": r"\documentclass{article}\begin{document}Hi \cite{k}\bibliographystyle{plain}"
                  r"\bibliography{z$(sh<q.sh)}\end{document}",
    "graphics_dollar": r"\documentclass{article}\usepackage{graphicx}\begin{document}"
                       r"\includegraphics{y$(sh<q.sh)}\end{document}",
}
out, seen = {}, {}
for name, doc in DOCS.items():
    work = cfg.work_root / name / "work"; (work / "sqa-out").mkdir(parents=True)
    (work / "main.tex").write_text(doc); (work / "q.sh").write_bytes(b"touch PWNED-kpsewhich\n")
    result, _files = jobs.compile_project(svc.sandbox, work, "pdflatex", "main.tex", svc.limits(60), 1 << 20)
    seen[name] = "' was written" in result["latexmk_output"] or "z$(sh<q.sh)" in result["latexmk_output"]
out["seen"] = seen
out["pwned"] = sorted(str(p.relative_to(cfg.work_root)) for p in cfg.work_root.rglob("PWNED*"))
print(json.dumps(out))
"""


def test_a_file_name_the_document_chooses_never_reaches_a_shell_in_the_real_compiler_image():
    out = _run_in_image(NAMED)
    assert out["pwned"] == [], out
    assert all(out["seen"][name] for name in ("idx_backtick", "idx_dollar", "bib_dollar")), out
