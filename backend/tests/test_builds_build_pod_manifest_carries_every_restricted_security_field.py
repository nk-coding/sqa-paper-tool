"""Guards for mode k8s (ADR 1): every build pod meets the ``restricted`` Pod Security Standard and
carries the limits the service maps onto it: non-root uid/gid 10002, RuntimeDefault seccomp, no
privilege escalation, all capabilities dropped, read-only root with emptyDir /work and /tmp (with
sizeLimit), the memory limit from COMPILER_MEM_MB, an ephemeral-storage limit,
activeDeadlineSeconds, no ServiceAccount token, no Service links, the chart's labels plus its own,
and an ownerReference to the compiler pod."""

from __future__ import annotations

import json

from k8s_fake_cluster import CHART_LABELS, POD_UID, configure
from sqa_compiler import build_pod, config


def _manifest(tmp_path, monkeypatch, role: str = "build", **env) -> dict:
    configure(tmp_path, monkeypatch, None, COMPILER_MEM_MB="3072", COMPILER_MAX_TIMEOUT="300", **env)
    return build_pod.manifest(config.load(), config.load_k8s(), "sqa-build-1", role,
                              {build_pod.ENV_URL: "http://10.0.0.5:8061"}, "abc123")


def test_a_build_pod_carries_every_restricted_security_field(tmp_path, monkeypatch):
    pod = _manifest(tmp_path, monkeypatch)
    spec = pod["spec"]
    assert spec["restartPolicy"] == "Never"
    assert spec["automountServiceAccountToken"] is False and spec["enableServiceLinks"] is False
    assert spec["activeDeadlineSeconds"] == 300 + 30
    assert spec["securityContext"] == {"runAsNonRoot": True, "runAsUser": 10002, "runAsGroup": 10002,
                                       "fsGroup": 10002, "seccompProfile": {"type": "RuntimeDefault"}}
    [container] = spec["containers"]
    assert container["command"] == ["python3", "-m", "sqa_compiler.runner"]
    sc = container["securityContext"]
    assert sc["allowPrivilegeEscalation"] is False and sc["readOnlyRootFilesystem"] is True
    assert sc["capabilities"] == {"drop": ["ALL"]} and sc["runAsNonRoot"] is True
    assert container["resources"] == {
        "requests": {"cpu": "500m", "memory": "512Mi", "ephemeral-storage": "1Gi"},
        "limits": {"memory": "3072Mi", "ephemeral-storage": "2Gi"}}
    mounts = {m["mountPath"]: m["name"] for m in container["volumeMounts"]}
    assert mounts == {"/work": "work", "/tmp": "tmp"}
    assert spec["volumes"] == [{"name": "work", "emptyDir": {"sizeLimit": "2Gi"}},
                               {"name": "tmp", "emptyDir": {"sizeLimit": "2Gi"}}]
    assert not {"hostNetwork", "hostPID", "hostIPC", "serviceAccountName"} & spec.keys()
    assert "privileged" not in json.dumps(pod)


def test_a_build_pod_carries_the_chart_labels_its_own_and_an_owner(tmp_path, monkeypatch):
    meta = _manifest(tmp_path, monkeypatch)["metadata"]
    assert meta["namespace"] == "papers"
    assert meta["labels"] == {**CHART_LABELS, build_pod.ROLE_LABEL: "build", build_pod.OWNER_LABEL: POD_UID,
                              build_pod.BUILD_LABEL: "abc123"}
    assert meta["ownerReferences"] == [{"apiVersion": "v1", "kind": "Pod", "name": "papers-compiler-0",
                                        "uid": POD_UID}]  # no blockOwnerDeletion: needs no extra RBAC


def test_the_chart_settings_reach_the_pod(tmp_path, monkeypatch):
    pod = _manifest(
        tmp_path, monkeypatch, role="pool", COMPILER_K8S_POOL_MAX_IDLE="1800",
        COMPILER_K8S_IMAGE_PULL_POLICY="Always", COMPILER_K8S_IMAGE_PULL_SECRETS='["regcred"]',
        COMPILER_K8S_BUILD_RESOURCES='{"requests": {"cpu": "1"}, "limits": {"cpu": "2"}}',
        COMPILER_K8S_WORK_SIZE_LIMIT="4Gi", COMPILER_K8S_NODE_SELECTOR='{"tex": "yes"}',
        COMPILER_K8S_TOLERATIONS='[{"key": "tex", "operator": "Exists", "effect": "NoSchedule"}]')
    spec, container = pod["spec"], pod["spec"]["containers"][0]
    assert spec["activeDeadlineSeconds"] == 1800 + 300 + 30  # a pool pod may first wait for its build
    assert container["image"].startswith("registry.example/") and container["imagePullPolicy"] == "Always"
    assert spec["imagePullSecrets"] == [{"name": "regcred"}] and spec["nodeSelector"] == {"tex": "yes"}
    assert spec["tolerations"][0]["key"] == "tex"
    assert container["resources"]["requests"]["cpu"] == "1" and container["resources"]["limits"]["cpu"] == "2"
    assert container["resources"]["limits"]["ephemeral-storage"] == "4Gi"
    assert spec["volumes"][0]["emptyDir"] == {"sizeLimit": "4Gi"}
    assert pod["metadata"]["labels"][build_pod.ROLE_LABEL] == "pool"
