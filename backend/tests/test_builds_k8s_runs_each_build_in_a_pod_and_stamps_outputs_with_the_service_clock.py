"""Guards for mode k8s (ADR 1): a run makes the full round trip through a build pod. The fake
Kubernetes API runs each pod's runner as a local subprocess. The service writes the files the run
created or changed back into the warm directory and stamps them with its own clock (the pod's mtimes
never decide what ``_collect`` sees as fresh), drops what the run deleted, deletes the pod, and the
pod calls back to the compiler pod's IP, never a Service name. TeX in the pod sees only the
``tex_env`` variables and cannot read the non-dumpable runner's environment."""

from __future__ import annotations

import os
import time

import pytest
from k8s_fake_cluster import CHART_LABELS, POD_IP, POD_UID, k8s_service, limits, project
from sqa_compiler import build_pod, jobs

OLD = 1_000_000_000  # 2001: what a pod with a wrong clock would stamp


def test_a_run_returns_changed_files_stamped_with_the_service_clock(tmp_path, monkeypatch):
    with k8s_service(tmp_path, monkeypatch) as (cluster, box):
        work = project(tmp_path, "p1", {"main.tex": b"Hello", "stale.txt": b"x", "sqa-out/keep.aux": b"a"})
        os.utime(work / "sqa-out" / "keep.aux", (OLD, OLD))
        script = ("cat main.tex > sqa-out/copy.txt && rm stale.txt && mkdir -p sqa-out/sec && "
                  f"echo b > sqa-out/sec/a.aux && touch -d @{OLD} sqa-out/copy.txt && echo done")
        before = time.time() - 0.05
        result = box.run(work, ["sh", "-c", script], limits(), 4096)

        assert (result.exit_code, result.timed_out) == (0, False) and "done" in result.output
        assert (work / "sqa-out" / "copy.txt").read_bytes() == b"Hello"
        assert (work / "sqa-out" / "copy.txt").stat().st_mtime >= before  # the service's clock
        assert (work / "sqa-out" / "sec" / "a.aux").read_bytes() == b"b\n"
        assert not (work / "stale.txt").exists()
        assert (work / "sqa-out" / "keep.aux").stat().st_mtime == OLD  # untouched: not sent back

        [name] = cluster.names("build")
        assert cluster.deleted == [name] and name not in cluster.pods
        pod = cluster.created[0]
        assert pod["metadata"]["namespace"] == "papers-jobs" and "ownerReferences" not in pod["metadata"]
        assert pod["metadata"]["labels"]["sqa-paper-tool/owner-uid"] == POD_UID
        assert CHART_LABELS.items() <= pod["metadata"]["labels"].items()


def test_the_callback_goes_to_the_pod_ip_not_a_service(tmp_path, monkeypatch):
    with k8s_service(tmp_path, monkeypatch) as (cluster, box):
        work = project(tmp_path, "p2", {"main.tex": b"x"})
        assert box.run(work, ["true"], limits(), 100).exit_code == 0
        url = cluster.env(cluster.names("build")[0])[build_pod.ENV_URL]
        assert url == f"http://{POD_IP}:{box.server.server_address[1]}"
    assert build_pod.callback_url("10.42.0.7", 8061) == "http://10.42.0.7:8061"
    assert build_pod.callback_url("fd00::7", 8061) == "http://[fd00::7]:8061"


def test_a_compile_in_a_build_pod_succeeds_with_fresh_outputs(tmp_path, monkeypatch):
    """jobs.compile_project unchanged: a fake latexmk in the pod writes a PDF with an old mtime."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "latexmk").write_text(
        "#!/bin/sh\nprintf '%%PDF-1.5 fake' > sqa-out/output.pdf\necho 'This is a log' > sqa-out/output.log\n"
        f"touch -d @{OLD} sqa-out/output.pdf sqa-out/output.log\necho latexmk ran\n")
    (bin_dir / "latexmk").chmod(0o755)
    with k8s_service(tmp_path, monkeypatch) as (cluster, box):
        cluster.extra_path = f"{bin_dir}:"
        work = project(tmp_path, "p3", {"main.tex": b"\\documentclass{article}"})
        result, files = jobs.compile_project(box, work, "lualatex", "main.tex", limits(), 4096)
    assert result["status"] == "success" and result["sandbox"] == "k8s"
    assert files["output.pdf"] == b"%PDF-1.5 fake" and "latexmk ran" in result["latexmk_output"]


@pytest.mark.skipif(os.geteuid() == 0, reason="root may read any process's environment")
def test_tex_cannot_read_the_runner_environment_or_its_tokens(tmp_path, monkeypatch):
    with k8s_service(tmp_path, monkeypatch) as (cluster, box):
        work = project(tmp_path, "p4", {"main.tex": b"x"})
        script = "env > sqa-out/env.txt; cat /proc/$PPID/environ > sqa-out/parent.txt 2>&1; echo rc=$?"
        result = box.run(work, ["sh", "-c", script], limits(), 4096)
        token = cluster.env(cluster.names("build")[0])[build_pod.ENV_TOKEN]
    env = (work / "sqa-out" / "env.txt").read_text()
    assert "openin_any=p" in env and "COMPILER_RUNNER" not in env and token not in env
    assert "rc=0" not in result.output and token not in (work / "sqa-out" / "parent.txt").read_text()
