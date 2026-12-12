"""Guards: the compile service never silently drops its sandbox. ``COMPILER_SANDBOX`` defaults to
``bwrap``; when bwrap cannot run, /health answers 503 (not ok) and every job is refused with an
explanation of the seccomp/AppArmor requirement. ``none`` must be set explicitly, is flagged in
/health, and disables lualatex (LuaTeX ``io.open`` reads absolute paths despite ``openin_any=p``)
unless ``COMPILER_ALLOW_LUALATEX_UNSANDBOXED=1``."""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "compiler"))

from sqa_compiler import config, sandbox, server  # noqa: E402

DOC = b"\\documentclass{article}\\begin{document}Hi\\end{document}\n"
IMAGE = os.environ.get("SQA_TEST_COMPILER_IMAGE", "sqa-paper-tool/compiler:local")


def _service(tmp_path, monkeypatch, mode: str, **env) -> server.Service:
    monkeypatch.setenv("COMPILER_WORK_ROOT", str(tmp_path))
    monkeypatch.delenv("COMPILER_SANDBOX", raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return server.Service(config.load(), sandbox.Sandbox(mode))


def _request(engine: str = "pdflatex") -> bytes:
    buf = io.BytesIO()
    req = {"engine": engine, "main": "main.tex", "manifest": {"main.tex": hashlib.sha256(DOC).hexdigest()}}
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, data in [(".sqa-request.json", json.dumps(req).encode()), ("main.tex", DOC)]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def test_the_default_is_bwrap_and_nothing_falls_back_to_none(tmp_path, monkeypatch):
    monkeypatch.delenv("COMPILER_SANDBOX", raising=False)
    assert config.load().sandbox == "bwrap"
    monkeypatch.setattr(sandbox, "_try_mode", lambda mode, scratch: False)
    for wanted in ("bwrap", "auto", "typo"):
        assert sandbox.probe(wanted, tmp_path).mode == sandbox.UNAVAILABLE
    assert sandbox.probe("none", tmp_path).mode == "none"


def test_without_bwrap_health_is_not_ok_and_jobs_are_refused(tmp_path, monkeypatch):
    svc = _service(tmp_path, monkeypatch, sandbox.UNAVAILABLE)
    status, body = svc.health()
    assert status == 503 and body["ok"] is False and "apparmor" in body["detail"].lower()
    for action in ("compile", "wordcount"):
        with pytest.raises(server.Refused) as err:
            svc.run("p1", action, _request())
        assert err.value.status == 503 and "seccomp" in err.value.detail
    with pytest.raises(RuntimeError):
        svc.sandbox.argv(tmp_path, ["latexmk"], svc.limits(10))


def test_explicit_none_is_flagged_and_disables_lualatex(tmp_path, monkeypatch):
    svc = _service(tmp_path, monkeypatch, "none")
    status, body = svc.health()
    assert status == 200 and body["sandbox"] == "none" and "single-tenant" in body["warning"].lower()
    assert "lualatex" not in body["engines"]
    with pytest.raises(server.Refused) as err:
        svc.run("p2", "compile", _request("lualatex"))
    assert err.value.code == "engine_disabled"
    allowed = _service(tmp_path, monkeypatch, "none", COMPILER_ALLOW_LUALATEX_UNSANDBOXED="1")
    assert "lualatex" in allowed.health()[1]["engines"]


def test_a_sandboxed_service_reports_ok_with_every_engine(tmp_path, monkeypatch):
    status, body = _service(tmp_path, monkeypatch, "bwrap").health()
    assert status == 200 and body["ok"] and "warning" not in body
    assert body["engines"] == ["lualatex", "pdflatex", "xelatex"]


def test_the_image_never_starts_unsandboxed_by_default():
    """Plain docker blocks user namespaces; the default image must then say so, not run bare."""
    if not shutil.which("docker"):
        pytest.skip("docker not available")
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode != 0:
        pytest.skip(f"compiler image {IMAGE} not built")
    code = ("import json; from sqa_compiler.config import load; from sqa_compiler.sandbox import probe; "
            "from sqa_compiler.server import Service; c = load(); "
            "print(json.dumps(Service(c, probe(c.sandbox, c.work_root / '.probe')).health()))")
    run = subprocess.run(["docker", "run", "--rm", "--network", "none", "--cap-drop", "ALL",
                          "-e", "COMPILER_WORK_ROOT=/tmp/w", "--entrypoint", "python3", IMAGE, "-c", code],
                         capture_output=True, text=True, timeout=120)
    status, body = json.loads(run.stdout.strip().splitlines()[-1])
    assert body["sandbox"] != "none"
    assert (status, body["ok"]) == ((200, True) if body["sandbox"].startswith("bwrap") else (503, False))
