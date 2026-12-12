"""Guards for mode k8s (ADR 1): the pod pool. A connected idle pool pod takes the next build; it
serves exactly that one build (its claim token is refused afterwards) and is deleted. The pool is
refilled to ``COMPILER_K8S_POOL`` idle pods and never beyond; an idle pod past
``COMPILER_K8S_POOL_MAX_IDLE`` and a failed one are replaced; without a connected idle pod a build gets
a pod of its own. /health reports wanted, idle and starting."""

from __future__ import annotations

from k8s_fake_cluster import FakeCluster, configure, internal_call, k8s_service, limits, probe, project
from sqa_compiler import build_pod, config, k8s


def test_a_pool_pod_serves_exactly_one_build_and_is_replaced(tmp_path, monkeypatch):
    with k8s_service(tmp_path, monkeypatch, COMPILER_K8S_POOL="1") as (cluster, box):
        cluster.wait_for(lambda: box.pool.status()["idle"] == 1)
        first = cluster.names("pool")[0]
        work = project(tmp_path, "p1", {"main.tex": b"one"})
        result = box.run(work, ["sh", "-c", "cat main.tex > sqa-out/out.txt"], limits(), 100)
        assert result.exit_code == 0 and (work / "sqa-out" / "out.txt").read_bytes() == b"one"
        assert cluster.names("build") == [] and first in cluster.deleted  # served by the pool pod

        env = cluster.env(first)
        claim = f"{env[build_pod.ENV_URL]}/internal/pool/{first}/claim"
        assert internal_call(claim, env[build_pod.ENV_TOKEN])[0] == 403  # one build, then never again

        cluster.wait_for(lambda: len(cluster.names("pool")) == 2 and box.pool.status()["idle"] == 1)
        second = cluster.names("pool")[1]
        assert box.run(work, ["true"], limits(), 100).exit_code == 0
        assert second in cluster.deleted and cluster.names("build") == []


def test_the_pool_refills_to_its_size_and_never_beyond(tmp_path, monkeypatch):
    with k8s_service(tmp_path, monkeypatch, kubelet=False, COMPILER_K8S_POOL="2") as (cluster, box):
        cluster.wait_for(lambda: len(cluster.names("pool")) == 2)
        for _ in range(5):
            box.pool.tick()
        assert len(cluster.names("pool")) == 2 and len(cluster.pods) == 2
        assert box.pool.status() == {"wanted": 2, "idle": 0, "starting": 2}

        # No pool pod is connected (they never started): the build gets a pod of its own.
        work = project(tmp_path, "p2", {"main.tex": b"x"})
        monkeypatch.setattr(k8s, "GRACE", 0.2)
        assert box.run(work, ["true"], limits(1), 100).timed_out
        assert len(cluster.names("build")) == 1 and len(cluster.names("pool")) == 2

        failed = cluster.names("pool")[0]
        cluster.set_status(failed, phase="Failed")
        box.pool.tick()
        assert failed in cluster.deleted and len(cluster.names("pool")) == 3
        assert len([n for n in cluster.pods if n.startswith("sqa-pool-")]) == 2


def test_an_idle_pool_pod_past_its_age_is_replaced(tmp_path, monkeypatch):
    with k8s_service(tmp_path, monkeypatch, kubelet=False, COMPILER_K8S_POOL="1",
                     COMPILER_K8S_POOL_MAX_IDLE="600") as (cluster, box):
        [old] = cluster.wait_for(lambda: cluster.names("pool"))
        box.pool.tick()
        assert cluster.names("pool") == [old]
        box.pool._pods[old].created -= 601
        box.pool.tick()
        assert old in cluster.deleted and old not in cluster.pods
        assert len(cluster.names("pool")) == 2 and len(cluster.pods) == 1


def test_a_start_sweeps_the_leftover_pods_of_this_compiler_pod_only(tmp_path, monkeypatch):
    cluster = FakeCluster(tmp_path, kubelet=False)
    try:
        configure(tmp_path, monkeypatch, cluster)
        cfg, k = config.load(), config.load_k8s()
        other = build_pod.manifest(cfg, k, "sqa-build-other", "build", {}, "other")
        other["metadata"]["labels"][build_pod.OWNER_LABEL] = "uid-of-another-replica"
        cluster.create(build_pod.manifest(cfg, k, "sqa-build-left", "build", {}, "left"))
        cluster.create(build_pod.manifest(cfg, k, "sqa-pool-left", "pool", {}))
        cluster.create(other)
        box = probe(tmp_path)
        box.start()
        box.stop()
        assert sorted(cluster.deleted) == ["sqa-build-left", "sqa-pool-left"]
        assert "sqa-build-other" in cluster.pods
    finally:
        cluster.close()
