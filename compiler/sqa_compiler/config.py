"""Compiler settings from the environment (all optional)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    host: str
    port: int
    internal_port: int      # mode k8s: build pods fetch input and post results here (never a Service)
    work_root: Path
    sandbox: str            # bwrap (default) | k8s (a pod per run) | none (opt-out, single-tenant only)
    allow_lualatex_unsandboxed: bool  # lualatex in sandbox "none" (LuaTeX io.open reads any path)
    max_timeout: int        # seconds; the request's timeout is capped at this
    mem_mb: int             # RLIMIT_AS per process
    cpu_seconds: int        # RLIMIT_CPU per process
    fsize_mb: int           # RLIMIT_FSIZE (largest file a run may write)
    nproc: int              # RLIMIT_NPROC (fork-bomb guard; counts the whole uid)
    max_warm: int           # warm project directories kept (LRU)
    max_body_mb: int        # largest request body (tar of changed files)
    max_parallel: int       # concurrent compiles across projects
    max_log_kb: int         # log/blg/stdout returned per run


def load() -> Config:
    return Config(
        host=os.environ.get("COMPILER_HOST", "0.0.0.0"),
        port=_int("COMPILER_PORT", 8060),
        internal_port=_int("COMPILER_INTERNAL_PORT", 8061),
        work_root=Path(os.environ.get("COMPILER_WORK_ROOT", "/var/lib/compiler")).resolve(),
        sandbox=os.environ.get("COMPILER_SANDBOX", "bwrap").strip().lower() or "bwrap",
        allow_lualatex_unsandboxed=os.environ.get("COMPILER_ALLOW_LUALATEX_UNSANDBOXED", "") == "1",
        max_timeout=_int("COMPILER_MAX_TIMEOUT", 300),
        mem_mb=_int("COMPILER_MEM_MB", 4096),
        cpu_seconds=_int("COMPILER_CPU_SECONDS", 240),
        fsize_mb=_int("COMPILER_FSIZE_MB", 512),
        nproc=_int("COMPILER_NPROC", 512),
        max_warm=_int("COMPILER_MAX_WARM", 50),
        max_body_mb=_int("COMPILER_MAX_BODY_MB", 256),
        max_parallel=_int("COMPILER_MAX_PARALLEL", 2),
        max_log_kb=_int("COMPILER_MAX_LOG_KB", 2048),
    )


@dataclass(frozen=True)
class K8sConfig:
    """Mode k8s: the compiler pod itself (downward API) and how its build pods look."""

    pod_name: str
    namespace: str                # the compiler pod's own namespace (no pod rights there)
    jobs_namespace: str           # where build pods run: holds nothing else (ADR 4 "The fence")
    pod_ip: str
    pod_uid: str
    image: str
    pull_policy: str
    pull_secrets: list[str]
    build_labels: dict[str, str]  # every build pod carries them (the chart's NetworkPolicies select them)
    pool: int                     # idle build pods kept ready
    pool_max_idle: int            # seconds before an idle pool pod is replaced
    build_resources: dict         # {"requests": {...}, "limits": {...}} on top of the defaults
    work_size_limit: str          # sizeLimit of /work and /tmp, the ephemeral-storage limit
    node_selector: dict[str, str]
    tolerations: list[dict]

    def missing(self) -> list[str]:
        """Settings without which no build pod can be created or call back."""
        required = {"COMPILER_POD_NAME": self.pod_name, "COMPILER_POD_NAMESPACE": self.namespace,
                    "COMPILER_POD_IP": self.pod_ip, "COMPILER_POD_UID": self.pod_uid,
                    "COMPILER_K8S_IMAGE": self.image, "COMPILER_K8S_JOBS_NAMESPACE": self.jobs_namespace}
        return [name for name, value in required.items() if not value]


def _json(name: str, kind: type, default: object, item: type | None = None) -> object:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = json.loads(raw)
    except ValueError as exc:
        raise ValueError(f"{name} is not valid JSON: {exc}") from exc
    values = value.values() if isinstance(value, dict) else value
    if not isinstance(value, kind) or (item is not None and not all(isinstance(v, item) for v in values)):
        raise ValueError(f"{name} must be a JSON {kind.__name__}"
                         + (f" of {item.__name__} values" if item else ""))
    return value


def load_k8s() -> K8sConfig:
    """Mode k8s settings; ValueError when a JSON setting does not parse or has the wrong shape."""
    env = os.environ.get
    resources = _json("COMPILER_K8S_BUILD_RESOURCES", dict, {}, dict)
    return K8sConfig(
        pod_name=env("COMPILER_POD_NAME", "").strip(),
        namespace=env("COMPILER_POD_NAMESPACE", "").strip(),
        jobs_namespace=env("COMPILER_K8S_JOBS_NAMESPACE", "").strip(),
        pod_ip=env("COMPILER_POD_IP", "").strip(),
        pod_uid=env("COMPILER_POD_UID", "").strip(),
        image=env("COMPILER_K8S_IMAGE", "").strip(),
        pull_policy=env("COMPILER_K8S_IMAGE_PULL_POLICY", "").strip() or "IfNotPresent",
        pull_secrets=_json("COMPILER_K8S_IMAGE_PULL_SECRETS", list, [], str),
        build_labels=_json("COMPILER_K8S_BUILD_LABELS", dict, {}, str),
        pool=max(0, _int("COMPILER_K8S_POOL", 1)),
        pool_max_idle=max(60, _int("COMPILER_K8S_POOL_MAX_IDLE", 3600)),
        build_resources=resources,
        work_size_limit=env("COMPILER_K8S_WORK_SIZE_LIMIT", "").strip() or "2Gi",
        node_selector=_json("COMPILER_K8S_NODE_SELECTOR", dict, {}, str),
        tolerations=_json("COMPILER_K8S_TOLERATIONS", list, [], dict),
    )
