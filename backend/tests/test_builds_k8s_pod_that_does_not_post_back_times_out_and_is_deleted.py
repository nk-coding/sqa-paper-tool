"""Guards for mode k8s (ADR 1): a build pod that never posts back (not scheduled, image never pulled,
runner gone) becomes a ``timed_out`` run once the build timeout plus the grace has passed; one that
ends without a result (evicted, OOM-killed) becomes an error at once. Either way the pod is deleted
and the reason reaches the build's output."""

from __future__ import annotations

import threading

from k8s_fake_cluster import k8s_service, limits, project
from sqa_compiler import k8s


def test_a_pod_that_never_posts_back_times_out_and_is_deleted(tmp_path, monkeypatch):
    monkeypatch.setattr(k8s, "GRACE", 0.5)
    monkeypatch.setattr(k8s, "POD_CHECK", 0.1)
    with k8s_service(tmp_path, monkeypatch, kubelet=False) as (cluster, box):
        work = project(tmp_path, "p1", {"main.tex": b"x"})
        results: dict = {}
        thread = threading.Thread(target=lambda: results.update(r=box.run(work, ["true"], limits(1), 100)))
        thread.start()
        [name] = cluster.wait_for(lambda: cluster.names("build"))
        unscheduled = {"type": "PodScheduled", "status": "False", "reason": "Unschedulable",
                       "message": "0/3 nodes are available"}
        cluster.set_status(name, conditions=[unscheduled])
        thread.join(timeout=20)
        result = results["r"]
        assert result.timed_out and result.exit_code is None
        assert "did not post a result" in result.output and "0/3 nodes are available" in result.output
        assert cluster.deleted == [name] and not cluster.pods


def test_an_evicted_pod_is_an_error_at_once_and_is_deleted(tmp_path, monkeypatch):
    monkeypatch.setattr(k8s, "POD_CHECK", 0.1)
    with k8s_service(tmp_path, monkeypatch, kubelet=False) as (cluster, box):
        work = project(tmp_path, "p2", {"main.tex": b"x"})
        results: dict = {}
        thread = threading.Thread(target=lambda: results.update(r=box.run(work, ["true"], limits(60), 100)))
        thread.start()
        [name] = cluster.wait_for(lambda: cluster.names("build"))
        cluster.set_status(name, phase="Failed", reason="Evicted",
                           message="Usage of EmptyDir volume \"work\" exceeds the limit \"2Gi\".")
        thread.join(timeout=20)
        result = results["r"]
        assert not result.timed_out and result.exit_code == -1 and result.duration_ms < 20_000
        assert "Evicted" in result.output and "exceeds the limit" in result.output
        assert cluster.deleted == [name]


def test_a_pod_past_its_active_deadline_counts_as_timed_out(tmp_path, monkeypatch):
    monkeypatch.setattr(k8s, "POD_CHECK", 0.1)
    with k8s_service(tmp_path, monkeypatch, kubelet=False) as (cluster, box):
        work = project(tmp_path, "p3", {"main.tex": b"x"})
        results: dict = {}
        thread = threading.Thread(target=lambda: results.update(r=box.run(work, ["true"], limits(60), 100)))
        thread.start()
        [name] = cluster.wait_for(lambda: cluster.names("build"))
        cluster.set_status(name, phase="Failed", reason="DeadlineExceeded")
        thread.join(timeout=20)
        assert results["r"].timed_out and cluster.deleted == [name]
