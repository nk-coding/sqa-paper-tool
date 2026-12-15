"""The build pod manifest (mode k8s, docs/develop/decisions/0001-one-pod-per-compile.md).

A build pod meets the ``restricted`` Pod Security Standard: non-root uid/gid 10002, RuntimeDefault
seccomp, no privilege escalation, all capabilities dropped, read-only root filesystem with emptyDir
``/work`` and ``/tmp``; no ServiceAccount token, no Service links in its environment. Its memory
limit is ``COMPILER_MEM_MB``, its lifetime ``activeDeadlineSeconds``. It runs in the jobs namespace
(``COMPILER_K8S_JOBS_NAMESPACE``, ADR 4 "The fence"), never beside the app; the chart's admission
policy refuses any other shape. No ownerReference: an owner in another namespace counts as absent,
and Kubernetes would collect the pod at once. The service sweeps its pods instead (``k8s.Pods``).
"""

from __future__ import annotations

from .config import Config, K8sConfig

RUN_AS = 10002
RUNNER_COMMAND = ["python3", "-m", "sqa_compiler.runner"]
COMPONENT = {"app.kubernetes.io/component": "compiler-build"}
ROLE_LABEL = "sqa-paper-tool/build-role"     # "pool" or "build"
OWNER_LABEL = "sqa-paper-tool/owner-uid"     # the compiler pod's uid
BUILD_LABEL = "sqa-paper-tool/build-id"
# The runner's environment (runner.py): where to call back, and either the build id with its input
# token (an on-demand pod) or the pool pod's own name with its claim token.
ENV_URL = "COMPILER_RUNNER_URL"
ENV_BUILD = "COMPILER_RUNNER_BUILD"
ENV_POOL = "COMPILER_RUNNER_POOL"
ENV_TOKEN = "COMPILER_RUNNER_TOKEN"
DEFAULT_REQUESTS = {"cpu": "500m", "memory": "512Mi", "ephemeral-storage": "1Gi"}
DEADLINE_GRACE = 30          # seconds past the build timeout before Kubernetes ends a pod
TERMINATION_GRACE = 5        # the runner exits on SIGTERM


def callback_url(pod_ip: str, port: int) -> str:
    """Where build pods call back: the compiler pod's own IP (the replica that holds the warm
    directory), never a Service name; a build pod needs no DNS."""
    host = f"[{pod_ip}]" if ":" in pod_ip else pod_ip
    return f"http://{host}:{port}"


def labels(k: K8sConfig, role: str, build_id: str | None = None) -> dict[str, str]:
    own = {ROLE_LABEL: role, OWNER_LABEL: k.pod_uid}
    if build_id:
        own[BUILD_LABEL] = build_id
    return {**COMPONENT, **k.build_labels, **own}


def deadline(cfg: Config, k: K8sConfig, role: str) -> int:
    """A build pod lives for one build; a pool pod may first wait ``pool_max_idle`` for it."""
    idle = k.pool_max_idle if role == "pool" else 0
    return idle + cfg.max_timeout + DEADLINE_GRACE


def _resources(cfg: Config, k: K8sConfig) -> dict:
    extra = k.build_resources
    return {
        "requests": {**DEFAULT_REQUESTS, **(extra.get("requests") or {})},
        "limits": {"memory": f"{cfg.mem_mb}Mi", "ephemeral-storage": k.work_size_limit,
                   **(extra.get("limits") or {})},
    }


def _container(cfg: Config, k: K8sConfig, env: dict[str, str]) -> dict:
    return {
        "name": "tex",
        "image": k.image,
        "imagePullPolicy": k.pull_policy,
        "command": RUNNER_COMMAND,
        "env": [{"name": key, "value": value} for key, value in env.items()],
        "securityContext": {
            "allowPrivilegeEscalation": False,
            "readOnlyRootFilesystem": True,
            "runAsNonRoot": True,
            "capabilities": {"drop": ["ALL"]},
            "seccompProfile": {"type": "RuntimeDefault"},
        },
        "resources": _resources(cfg, k),
        "volumeMounts": [{"name": "work", "mountPath": "/work"}, {"name": "tmp", "mountPath": "/tmp"}],
    }


def manifest(cfg: Config, k: K8sConfig, name: str, role: str, env: dict[str, str],
             build_id: str | None = None) -> dict:
    """The pod for one build (``role`` "build") or for the pool (``role`` "pool")."""
    spec = {
        "restartPolicy": "Never",
        "automountServiceAccountToken": False,
        "enableServiceLinks": False,
        "activeDeadlineSeconds": deadline(cfg, k, role),
        "terminationGracePeriodSeconds": TERMINATION_GRACE,
        "securityContext": {
            "runAsNonRoot": True, "runAsUser": RUN_AS, "runAsGroup": RUN_AS, "fsGroup": RUN_AS,
            "seccompProfile": {"type": "RuntimeDefault"},
        },
        "containers": [_container(cfg, k, env)],
        "volumes": [{"name": vol, "emptyDir": {"sizeLimit": k.work_size_limit}} for vol in ("work", "tmp")],
    }
    if k.pull_secrets:
        spec["imagePullSecrets"] = [{"name": secret} for secret in k.pull_secrets]
    if k.node_selector:
        spec["nodeSelector"] = k.node_selector
    if k.tolerations:
        spec["tolerations"] = k.tolerations
    metadata = {"name": name, "namespace": k.jobs_namespace, "labels": labels(k, role, build_id)}
    return {"apiVersion": "v1", "kind": "Pod", "metadata": metadata, "spec": spec}
