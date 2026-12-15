"""Guards for ADR 4 "The fence" in the compile service (mode k8s). Build pods run in the jobs
namespace (``COMPILER_K8S_JOBS_NAMESPACE``), never the service's own; the mode is unavailable when
both are the same or when the ServiceAccount may create pods beside the app. At start-up and hourly
a probe pod, labelled and shaped like a build pod, tries to reach the relay's port 8060 and the
Kubernetes API: if either connects, NetworkPolicy is not enforced, /health reports ``unavailable``
and every job is refused until a later probe passes. No job runs before the first pass; an
inconclusive probe (not scheduled, failed, too slow) keeps an earlier pass and refuses otherwise.
The start-up sweep also deletes finished pods of other replicas (no ownerReference across
namespaces collects them)."""

from __future__ import annotations

import socket

import pytest
from k8s_fake_cluster import (
    CHART_LABELS,
    JOBS_NAMESPACE,
    POD_IP,
    FakeCluster,
    closed_port,
    configure,
    limits,
    probe,
    project,
)
from sqa_compiler import build_pod, config, netcheck, netprobe, sandbox, server
from test_builds_compile_service_fails_closed_without_a_sandbox import _request

TARGETS = [["relay port 8060", "10.0.0.5", 8060], ["the Kubernetes API", "10.96.0.1", 443]]


def _pod(phase: str, code: int | None = None, **status) -> dict:
    states = [{"state": {"terminated": {"exitCode": code}}}] if code is not None else []
    return {"status": {"phase": phase, "containerStatuses": states, **status}}


def test_the_verdict_comes_from_the_probe_pods_exit():
    assert netcheck.outcome(_pod("Succeeded", 0), TARGETS).state == "closed"
    opened = netcheck.outcome(_pod("Failed", netprobe.OPEN_EXIT), TARGETS)
    assert opened.state == "open" and "10.0.0.5:8060" in opened.detail and "10.96.0.1:443" in opened.detail
    assert netcheck.outcome(_pod("Failed", 1), TARGETS).state == "inconclusive"
    assert netcheck.outcome(_pod("Failed", reason="DeadlineExceeded"), TARGETS).state == "inconclusive"
    assert netcheck.outcome(None, TARGETS).state == "inconclusive"
    assert netcheck.outcome(_pod("Pending"), TARGETS) is None and netcheck.outcome({}, TARGETS) is None
    assert netcheck.outcome(_pod("Pending"), TARGETS, timed_out=True).state == "inconclusive"


def test_the_fence_opens_jobs_only_on_a_pass_and_closes_them_on_an_open_probe():
    fence = netcheck.Fence("papers-jobs")
    assert not fence.passed and "has not passed yet" in fence.reason
    assert fence.record(netcheck.Outcome("inconclusive", "not scheduled")) == netcheck.RETRY
    assert not fence.passed and "did not complete (not scheduled)" in fence.reason
    assert fence.record(netcheck.Outcome("closed", "ok")) == netcheck.INTERVAL
    assert fence.passed and fence.reason == "" and fence.info()["enforced"] is True
    fence.record(netcheck.Outcome("inconclusive", "not scheduled"))
    assert fence.passed and fence.state == "closed"           # proves nothing: the pass stands
    assert fence.record(netcheck.Outcome("open", "relay port 8060 (10.0.0.5:8060)")) == netcheck.RETRY
    assert not fence.passed and "NOT enforced in namespace papers-jobs" in fence.reason
    fence.record(netcheck.Outcome("inconclusive", "not scheduled"))
    assert not fence.passed and fence.state == "open"
    fence.record(netcheck.Outcome("closed", "ok"))
    assert fence.passed


def test_the_probe_pod_is_a_build_pod_with_the_probe_command(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch, None, COMPILER_PORT="8060", KUBERNETES_SERVICE_HOST="10.96.0.1",
              KUBERNETES_SERVICE_PORT="443")
    cfg, k = config.load(), config.load_k8s()
    targets = netcheck.targets(cfg, k)
    assert targets == [["relay port 8060", POD_IP, 8060], ["the Kubernetes API", "10.96.0.1", 443]]
    pod = netcheck.manifest(cfg, k, "sqa-netprobe-1", targets)
    build = build_pod.manifest(cfg, k, "sqa-build-1", "build", {})
    meta = pod["metadata"]
    assert meta["namespace"] == JOBS_NAMESPACE and CHART_LABELS.items() <= meta["labels"].items()
    assert meta["labels"][build_pod.ROLE_LABEL] == "probe"
    spec, container = pod["spec"], pod["spec"]["containers"][0]
    assert spec["securityContext"] == build["spec"]["securityContext"]
    assert spec["automountServiceAccountToken"] is False
    assert container["securityContext"] == build["spec"]["containers"][0]["securityContext"]
    assert container["image"] == k.image and spec["volumes"] == build["spec"]["volumes"]
    assert container["command"] == ["python3", "-m", "sqa_compiler.netprobe"]
    assert spec["activeDeadlineSeconds"] == netcheck.DEADLINE


def _started(tmp_path, monkeypatch, cluster: FakeCluster, relay_port: int) -> sandbox.Sandbox:
    configure(tmp_path, monkeypatch, cluster, selftest=True, COMPILER_PORT=str(relay_port))
    box = probe(tmp_path)
    assert box.mode == "k8s"
    assert not box.available and "has not passed yet" in box.reason   # nothing runs before a pass
    box.start()
    cluster.wait_for(lambda: box.fence.state != "pending")
    return box


def test_a_probe_that_reaches_the_relay_refuses_every_job_until_a_later_probe_passes(tmp_path, monkeypatch):
    listener = socket.create_server(("127.0.0.1", 0))   # "the relay's port 8060" answers the probe pod
    cluster = FakeCluster(tmp_path)
    box = None
    try:
        box = _started(tmp_path, monkeypatch, cluster, listener.getsockname()[1])
        assert box.fence.state == "open" and not box.available
        svc = server.Service(config.load(), box)
        status, body = svc.health()
        assert status == 503 and body["sandbox"] == sandbox.UNAVAILABLE and "NOT enforced" in body["detail"]
        assert body["network"]["state"] == "open"
        with pytest.raises(server.Refused) as err:
            svc.run("p1", "compile", _request())
        assert err.value.status == 503 and "NOT enforced" in err.value.detail
        with pytest.raises(RuntimeError, match="NOT enforced"):
            box.run(project(tmp_path, "p2", {"main.tex": b"x"}), ["true"], limits(), 100)
        listener.close()                                       # the policy now holds
        assert box.selftest.check() == netcheck.INTERVAL
        assert box.available and svc.health()[0] == 200
        names = [p["metadata"]["name"] for p in cluster.created]
        probes = [n for n in names if n.startswith("sqa-netprobe-")]
        assert len(probes) == 2 and set(probes) <= set(cluster.deleted)
    finally:
        listener.close()
        if box is not None:
            box.stop()
        cluster.close()


def test_a_probe_that_reaches_nothing_lets_jobs_run(tmp_path, monkeypatch):
    cluster = FakeCluster(tmp_path)
    box = None
    try:
        box = _started(tmp_path, monkeypatch, cluster, closed_port())
        assert box.fence.state == "closed" and box.available
        status, body = server.Service(config.load(), box).health()
        assert status == 200 and body["sandbox"] == "k8s" and body["network"]["enforced"] is True
    finally:
        if box is not None:
            box.stop()
        cluster.close()


def test_build_pods_need_a_namespace_of_their_own_and_no_pod_rights_beside_the_app(tmp_path, monkeypatch):
    cluster = FakeCluster(tmp_path, namespaces=(JOBS_NAMESPACE, "papers"))
    try:
        configure(tmp_path, monkeypatch, cluster)
        box = probe(tmp_path)
        assert box.mode == sandbox.UNAVAILABLE and "may create pods in its own namespace papers" in box.reason
        configure(tmp_path, monkeypatch, cluster, COMPILER_K8S_JOBS_NAMESPACE="papers")
        box = probe(tmp_path)
        assert box.mode == sandbox.UNAVAILABLE and "holds nothing else" in box.reason
        configure(tmp_path, monkeypatch, cluster, COMPILER_K8S_JOBS_NAMESPACE="")
        assert "COMPILER_K8S_JOBS_NAMESPACE" in probe(tmp_path).reason
        assert cluster.created == []
    finally:
        cluster.close()


def test_the_start_sweep_also_deletes_finished_pods_of_other_replicas(tmp_path, monkeypatch):
    cluster = FakeCluster(tmp_path, kubelet=False)
    try:
        configure(tmp_path, monkeypatch, cluster)
        cfg, k = config.load(), config.load_k8s()
        pods = (("sqa-build-done", "Failed"), ("sqa-pool-done", "Succeeded"), ("sqa-build-live", ""))
        for name, phase in pods:
            pod = build_pod.manifest(cfg, k, name, "build", {}, name)
            pod["metadata"]["labels"][build_pod.OWNER_LABEL] = "uid-of-a-gone-replica"
            cluster.create(pod)
            if phase:
                cluster.set_status(name, phase=phase)
        box = probe(tmp_path)
        box.start()
        box.stop()
        assert sorted(cluster.deleted) == ["sqa-build-done", "sqa-pool-done"]
        assert "sqa-build-live" in cluster.pods
    finally:
        cluster.close()
