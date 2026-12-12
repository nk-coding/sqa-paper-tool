"""The two jobs the service runs in a synced project directory: latexmk and texcount.

User-controlled strings reach exactly one argv position: the main file, validated by ``safe_main``
and always passed as ``./<main>`` so it can never read as an option (latexmk has no ``--``; it
turns ``--x`` into ``-x``). The engine is a whitelisted flag; jobname and outdir are constants, so
bibtex/biber/makeindex, which latexmk runs on ``output``, see no user input at all. texcount runs
from a copy whose two-argument ``open`` (a ``|`` in an ``\\input`` name ran a command) is patched to
read-only three-argument form at image build time (infra/Dockerfile.compiler).
"""

from __future__ import annotations

import io
import json
import os
import tarfile
import time
from pathlib import Path

from .outputs import parse_texcount, rewrite_synctex
from .sandbox import Limits, Sandbox
from .workspace import OUTDIR, SyncError, safe_main

ENGINE_FLAGS = {"pdflatex": "-pdf", "xelatex": "-xelatex", "lualatex": "-lualatex"}
JOBNAME = "output"
MAX_POSITIONS = 8 * 1024 * 1024  # bytes of output.sqapos returned at most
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


def _read_head(path: Path, limit: int) -> str | None:
    try:
        with path.open("rb") as fh:
            data = fh.read(limit + 1)
    except OSError:
        return None
    text = data[:limit].decode("utf-8", "replace")
    return text + "\n[log truncated]\n" if len(data) > limit else text


def _roots(sandbox: Sandbox, work: Path) -> list[str]:
    roots = [str(work)]
    if sandbox.cwd_in_sandbox:
        roots.insert(0, sandbox.cwd_in_sandbox)
    return roots


def _fresh(path: Path, since: float) -> bool:
    try:
        return path.stat().st_mtime >= since
    except OSError:
        return False


def _collect(sandbox: Sandbox, work: Path, started: float, max_log: int) -> dict[str, bytes]:
    """Outputs of this run. When latexmk ran nothing (sources unchanged since a run with the same
    errors) the previous outputs are still the right ones; when the engine ran but wrote no PDF,
    an older PDF/SyncTeX must not be handed out."""
    out = work / OUTDIR
    engine_ran = _fresh(out / f"{JOBNAME}.log", started)
    files: dict[str, bytes] = {}
    pdf, synctex = out / f"{JOBNAME}.pdf", out / f"{JOBNAME}.synctex.gz"
    if pdf.is_file() and (_fresh(pdf, started) or not engine_ran):
        files["output.pdf"] = pdf.read_bytes()
        positions = _read_head(out / f"{JOBNAME}.sqapos", MAX_POSITIONS)
        if positions is not None:  # the position markers of a shadow build (backend builds/markers)
            files["output.sqapos"] = positions.encode("utf-8")
        if synctex.is_file():
            try:
                files["output.synctex.gz"] = rewrite_synctex(synctex.read_bytes(), _roots(sandbox, work))
            except (OSError, EOFError, ValueError):
                pass
    for name in ("log", "blg"):
        text = _read_head(out / f"{JOBNAME}.{name}", max_log)
        if text is not None:
            files[f"output.{name}"] = text.encode("utf-8")
    return files


def compile_project(sandbox: Sandbox, work: Path, engine: str, main: str, limits: Limits,
                    max_log: int) -> tuple[dict, dict[str, bytes]]:
    """Run latexmk; return (result json, {name: bytes} of output.pdf/.synctex.gz/.log/.blg)."""
    (work / OUTDIR).mkdir(exist_ok=True)
    started = time.time() - 0.05  # file mtimes use the coarse kernel clock
    run = sandbox.run(work, latexmk_cmd(engine, main), limits, max_log)
    files = _collect(sandbox, work, started, max_log)
    if not run.timed_out and "output.log" not in files:
        # latexmk skips a rerun after errors when no source changed; without a log there is
        # nothing to show, so force one pass.
        run = sandbox.run(work, latexmk_cmd(engine, main, force=True), limits, max_log)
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
    if run.timed_out:
        return {"error": "timeout"}
    counts = parse_texcount(run.output, _roots(sandbox, work))
    if run.exit_code != 0 and not counts["per_file"]:
        return {"error": run.output[-2000:]}
    return counts
