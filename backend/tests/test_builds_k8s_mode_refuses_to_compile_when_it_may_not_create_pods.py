"""Guards for mode k8s (ADR 1): ``COMPILER_SANDBOX=k8s`` fails closed. When the ServiceAccount may not
create (or delete, get, list) pods, the API cannot be reached, the service does not run in a pod, or
the pod IP/name/uid or the build image are not set, the mode is ``unavailable``: /health answers 503
with the reason and every compile is refused with it. TeX never runs in the service pod instead.
When everything is in place and the network self-test has passed, /health reports
``"sandbox": "k8s"``, every engine (lualatex too), the pool and the self-test. The bwrap and none
modes are unchanged."""

from __future__ import annotations

import pytest
from k8s_fake_cluster import FakeCluster, configure, limits, probe, project
from sqa_compiler import config, netcheck, sandbox, server
from test_builds_compile_service_fails_closed_without_a_sandbox import _request


def _refused(tmp_path, box: sandbox.Sandbox) -> str:
    """The reason a service with this sandbox gives in /health and for every job."""
    svc = server.Service(config.load(), box)
    status, body = svc.health()
    assert status == 503 and body["ok"] is False and body["sandbox"] == sandbox.UNAVAILABLE
    for action in ("compile", "wordcount"):
        with pytest.raises(server.Refused) as err:
            svc.run("p1", action, _request())
        assert err.value.status == 503 and err.value.detail == body["detail"]
    with pytest.raises(RuntimeError):
        box.argv(tmp_path, ["latexmk"], limits())
    return body["detail"]


def test_a_service_account_that_may_not_create_pods_disables_compiling(tmp_path, monkeypatch):
    cluster = FakeCluster(tmp_path, allowed=("get", "list", "delete"))
    try:
        configure(tmp_path, monkeypatch, cluster)
        detail = _refused(tmp_path, probe(tmp_path))
        assert "may not create pods in namespace papers-jobs" in detail and "never falls back" in detail
        assert cluster.created == []
    finally:
        cluster.close()


def test_missing_pod_settings_disable_compiling(tmp_path, monkeypatch):
    cluster = FakeCluster(tmp_path)
    try:
        configure(tmp_path, monkeypatch, cluster, COMPILER_POD_IP="", COMPILER_K8S_IMAGE="")
        detail = _refused(tmp_path, probe(tmp_path))
        assert "COMPILER_POD_IP" in detail and "COMPILER_K8S_IMAGE" in detail
        configure(tmp_path, monkeypatch, cluster, COMPILER_K8S_BUILD_LABELS="{not json")
        assert "COMPILER_K8S_BUILD_LABELS" in _refused(tmp_path, probe(tmp_path))
    finally:
        cluster.close()


def test_an_unreachable_api_or_no_pod_disables_compiling(tmp_path, monkeypatch):
    from sqa_compiler import kube

    configure(tmp_path, monkeypatch, None)
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    assert "does not run in a pod" in _refused(tmp_path, probe(tmp_path))
    (tmp_path / "token").write_text("t")
    monkeypatch.setattr(kube, "in_cluster", lambda: kube.KubeClient("http://127.0.0.1:9", tmp_path / "token"))
    assert "unreachable" in _refused(tmp_path, probe(tmp_path))


def test_a_working_k8s_mode_reports_itself_its_pool_and_every_engine(tmp_path, monkeypatch):
    cluster = FakeCluster(tmp_path)
    try:
        configure(tmp_path, monkeypatch, cluster, COMPILER_K8S_POOL="2")
        box = probe(tmp_path)
        before = server.Service(config.load(), box).health()
        box.fence.record(netcheck.Outcome("closed", "no forbidden address answered"))
        status, body = server.Service(config.load(), box).health()
    finally:
        cluster.close()
    assert before[0] == 503 and "network self-test has not passed" in before[1]["detail"]
    assert box.mode == "k8s" and status == 200 and body["ok"] is True and body["sandbox"] == "k8s"
    assert body["engines"] == ["lualatex", "pdflatex", "xelatex"] and "warning" not in body
    assert body["pool"] == {"wanted": 2, "idle": 0, "starting": 0}
    assert body["network"]["state"] == "closed" and body["network"]["enforced"] is True


def test_bwrap_and_none_are_unchanged(tmp_path, monkeypatch):
    monkeypatch.setenv("COMPILER_WORK_ROOT", str(tmp_path / "warm"))
    for mode in ("bwrap", "none"):
        body = server.Service(config.load(), sandbox.Sandbox(mode)).health()[1]
        assert body["sandbox"] == mode and "pool" not in body
    assert sandbox.probe("none", tmp_path).mode == "none"
    work = project(tmp_path, "local", {"main.tex": b"x"})
    run = sandbox.Sandbox("none").run(work, ["sh", "-c", "pwd; echo $openout_any"], limits(), 1000)
    assert run.exit_code == 0 and run.output.split() == [str(work), "p"]
