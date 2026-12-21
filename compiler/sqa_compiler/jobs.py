"""The two jobs the service runs in a synced project directory: latexmk and texcount.

Of the request, only the main file reaches latexmk's command line: validated by ``safe_main`` and
always passed as ``./<main>`` so it can never read as an option (latexmk has no ``--``; it turns
``--x`` into ``-x``). The engine is a whitelisted flag; jobname and outdir are constants. The
document itself still chooses file names latexmk acts on: every ``.idx`` file it writes gets a
makeindex run, a ``.bbl`` it reads (with its ``.aux``) a bibtex run, and unresolved
``\\bibliography``/graphics names are looked up with kpsewhich. latexmk would hand all of these to
``/bin/sh``; the service's ``LATEXMKRC`` (compiler/latexmkrc) runs makeindex, bibtex, biber and
kpsewhich as argument lists instead, so a name like ``x$(id).idx`` is just a file name. texcount runs
from a copy whose two-argument ``open`` (a ``|`` in an ``\\input`` name ran a command) is patched to
read-only three-argument form at image build time (infra/Dockerfile.compiler). After every run the
outputs are read without following links (``nofollow``, see ``_collect``).
"""

from __future__ import annotations

import io
import json
import os
import tarfile
import time
from pathlib import Path

from . import nofollow
from .outputs import cite_lines, included_aux, parse_texcount, rewrite_synctex
from .sandbox import Limits, Sandbox, project_home_path
from .workspace import OUTDIR, SyncError, safe_main

ENGINE_FLAGS = {"pdflatex": "-pdf", "xelatex": "-xelatex", "lualatex": "-lualatex"}
JOBNAME = "output"
MAX_POSITIONS = 8 * 1024 * 1024  # bytes of output.sqapos returned at most
MAX_AUX = 8 * 1024 * 1024  # bytes read of an .aux or .bbl for the citation labels
# Patched texcount (see the module docstring); under /usr so bwrap's read-only /usr bind has it.
TEXCOUNT = os.environ.get("COMPILER_TEXCOUNT", "/usr/local/share/sqa-compiler/texcount.pl")
# The service's own latexmk rules (glossaries, nomenclature; compiler/latexmkrc), read after -norc.
LATEXMKRC = os.environ.get("COMPILER_LATEXMKRC", "/usr/local/share/sqa-compiler/latexmkrc")


def _main_arg(main: str) -> str:
    return "./" + safe_main(main)


def latexmk_cmd(engine: str, main: str, force: bool = False) -> list[str]:
    """latexmk without project or user rc files (a latexmkrc is Perl code), only the service's own
    fixed rules (``LATEXMKRC``), and with restricted shell escape (``sandbox.SHELL_ESCAPE_COMMANDS``)."""
    if engine not in ENGINE_FLAGS:
        raise SyncError(f"unknown engine {engine!r}")
    return [
        "latexmk", "-norc", "-r", LATEXMKRC, ENGINE_FLAGS[engine], "-f", *(["-g"] if force else []),
        "-synctex=1", "-interaction=nonstopmode", "-file-line-error", "-shell-restricted",
        f"-outdir={OUTDIR}", f"-jobname={JOBNAME}", _main_arg(main),
    ]


def texcount_cmd(main: str) -> list[str]:
    return ["perl", TEXCOUNT, "-inc", "-sum", "-utf8", "-q", _main_arg(main)]


def _head(data: bytes, limit: int) -> bytes:
    text = data[:limit].decode("utf-8", "replace")
    return (text + "\n[log truncated]\n" if len(data) > limit else text).encode("utf-8")


def _roots(sandbox: Sandbox, work: Path) -> list[str]:
    roots = [str(work)]
    if sandbox.cwd_in_sandbox:
        roots.insert(0, sandbox.cwd_in_sandbox)
    return roots


def _output(out: int, ext: str, limit: int | None = None) -> tuple[bytes, os.stat_result] | None:
    """output.<ext> in sqa-out (descriptor ``out``): up to ``limit`` + 1 bytes and its stat, if a
    regular file."""
    return nofollow.read_file(out, f"{JOBNAME}.{ext}", None if limit is None else limit + 1)


def _included(work: Path, aux: bytes) -> list[bytes]:
    """The included chapters' .aux files, ``MAX_AUX`` bytes of them at most."""
    parts, left = [], MAX_AUX
    for name in included_aux(aux):
        folder, _, base = name.rpartition("/")
        try:
            fd = nofollow.open_dir(work, f"{OUTDIR}/{folder}")
        except OSError:
            continue
        try:
            found = nofollow.read_file(fd, base, left)
        finally:
            os.close(fd)
        if found is not None:
            parts.append(found[0])
            left -= len(found[0])
        if left <= 0:
            break
    return parts


def _cites(work: Path, out: int) -> dict[str, bytes]:
    """What names the printed citation labels (backend builds/cite_labels): the ``\\bibcite`` lines of
    the .aux and the .aux files it includes, and biblatex's .bbl (which writes no such lines)."""
    found, files = _output(out, "aux", MAX_AUX), {}
    if found is not None:
        files["output.aux"] = cite_lines([found[0], *_included(work, found[0])])
    bbl = _output(out, "bbl", MAX_AUX)
    if bbl is not None and b"\\datalist" in bbl[0] and len(bbl[0]) <= MAX_AUX:
        files["output.bbl"] = bbl[0]
    return files


def _collect(sandbox: Sandbox, work: Path, started: float, max_log: int) -> dict[str, bytes]:
    """Outputs of this run. When latexmk ran nothing (sources unchanged since a run with the same
    errors) the previous outputs are still the right ones; when the engine ran but wrote no PDF,
    an older PDF/SyncTeX must not be handed out. Only regular files of sqa-out/ itself count,
    opened without following a link (``nofollow``): a run cannot hand in another project's files."""
    try:
        out = nofollow.open_dir(work, OUTDIR)
    except OSError:
        return {}
    try:
        log, files = _output(out, "log", max_log), {}
        engine_ran = log is not None and log[1].st_mtime >= started
        pdf = _output(out, "pdf")
        if pdf is not None and (pdf[1].st_mtime >= started or not engine_ran):
            files["output.pdf"] = pdf[0]
            files.update(_cites(work, out))
            positions = _output(out, "sqapos", MAX_POSITIONS)
            if positions is not None:  # the position markers of a shadow build (backend builds/markers)
                files["output.sqapos"] = _head(positions[0], MAX_POSITIONS)
            synctex = _output(out, "synctex.gz")
            if synctex is not None:
                try:
                    files["output.synctex.gz"] = rewrite_synctex(synctex[0], _roots(sandbox, work))
                except (OSError, EOFError, ValueError):
                    pass
        for ext, found in (("log", log), ("blg", _output(out, "blg", max_log))):
            if found is not None:
                files[f"output.{ext}"] = _head(found[0], max_log)
        return files
    finally:
        os.close(out)


def _after_run(work: Path) -> None:
    """Drop the symlinks and special files a run left in the project and its home (``nofollow``)."""
    nofollow.remove_specials(work)
    nofollow.remove_specials(project_home_path(work))


def compile_project(sandbox: Sandbox, work: Path, engine: str, main: str, limits: Limits,
                    max_log: int) -> tuple[dict, dict[str, bytes]]:
    """Run latexmk; return (result json, {name: bytes} of output.pdf/.synctex.gz/.log/.blg/.aux/.bbl)."""
    os.close(nofollow.open_dir(work, OUTDIR, create=True))
    started = time.time() - 0.05  # file mtimes use the coarse kernel clock
    run = sandbox.run(work, latexmk_cmd(engine, main), limits, max_log)
    _after_run(work)
    files = _collect(sandbox, work, started, max_log)
    if not run.timed_out and "output.log" not in files:
        # latexmk skips a rerun after errors when no source changed; without a log there is
        # nothing to show, so force one pass.
        run = sandbox.run(work, latexmk_cmd(engine, main, force=True), limits, max_log)
        _after_run(work)
        files = _collect(sandbox, work, started, max_log)
    if run.timed_out:
        status = "timeout"
    elif run.exit_code == 0 and "output.pdf" in files:
        status = "success"
    else:
        status = "failed"
    result = {"status": status, "exit_code": run.exit_code, "duration_ms": run.duration_ms,
              "sandbox": sandbox.mode, "latexmk_output": run.output}
    return result, files


def result_tar(result: dict, files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, data in [("result.json", json.dumps(result).encode("utf-8")), *files.items()]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def wordcount(sandbox: Sandbox, work: Path, main: str, limits: Limits, max_log: int) -> dict:
    run = sandbox.run(work, texcount_cmd(main), limits, max_log)
    _after_run(work)
    if run.timed_out:
        return {"error": "timeout"}
    counts = parse_texcount(run.output, _roots(sandbox, work))
    if run.exit_code != 0 and not counts["per_file"]:
        return {"error": run.output[-2000:]}
    return counts
