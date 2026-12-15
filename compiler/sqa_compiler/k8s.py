"""Mode k8s: every run in a build pod of its own (docs/develop/decisions/0001-one-pod-per-compile.md).

``K8sSandbox.run`` keeps the ``Sandbox.run`` contract: it packs the project directory and its home
(``broker.Broker.open``), hands the build to an idle pool pod or creates a build pod for it, waits
until the pod posts back the files the run created or changed, writes them into the warm directory
(stamped with this service's clock), deletes the pod and returns a ``RunResult``. A pod that ends
without posting back is an error, one that does not post back in time is ``timed_out``; either way
it is deleted. Build pods run in the jobs namespace (``COMPILER_K8S_JOBS_NAMESPACE``, ADR 4 "The
fence"), never in the service's own, and no job runs until the network self-test (``netcheck.py``)
has shown that NetworkPolicy is enforced there. A build's states::

    open ──hand_over / create pod──▶ handed out ──input fetched / claimed──▶ running
         ──result posted──▶ done ──apply, delete pod──▶ closed
         (pod failed or gone: error; deadline passed: timed_out; both delete the pod and close)
"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from . import internal, kube
from .broker import Broker, Build, apply_output
from .build_pod import (
    COMPONENT,
    ENV_BUILD,
    ENV_POOL,
    ENV_TOKEN,
    ENV_URL,
    OWNER_LABEL,
    ROLE_LABEL,
    callback_url,
    manifest,
)
from .config import Config, K8sConfig, load_k8s
from .kube import KubeClient, KubeError
from .netcheck import Fence, NetworkSelfTest
from .pool import Pool
from .sandbox import UNAVAILABLE, Limits, RunResult, Sandbox, project_home

log = logging.getLogger("sqa_compiler.k8s")
GRACE = 30.0       # seconds a build may take beyond its timeout (pod start-up, transfer)
POD_CHECK = 2.0    # seconds between pod status checks while waiting for a result
VERBS = ("create", "get", "list", "delete")
FINISHED = ("Succeeded", "Failed")
K8S_REQUIRED = (
    "COMPILER_SANDBOX=k8s, but the compile service cannot run build pods: {}. It needs a ServiceAccount "
    "token with a Role that allows pods create/get/list/delete in the jobs namespace "
    "COMPILER_K8S_JOBS_NAMESPACE and no pod rights in its own (Helm compiler.sandbox: k8s renders both), "
    "the downward-API variables COMPILER_POD_NAME, COMPILER_POD_NAMESPACE, COMPILER_POD_IP and "
    "COMPILER_POD_UID, and COMPILER_K8S_IMAGE. Compiling is disabled; it never falls back to running "
    "TeX in the service pod."
)


class Pods:
    """This compiler pod's build pods in the Kubernetes API (all in the jobs namespace)."""

    def __init__(self, client: KubeClient, cfg: Config, k: K8sConfig):
        self.client, self.cfg, self.k = client, cfg, k
        self.callback = ""  # http://<pod IP>:<internal port>, set once the internal server is bound

    def create(self, name: str, role: str, env: dict[str, str], build_id: str | None = None) -> None:
        pod = manifest(self.cfg, self.k, name, role, {ENV_URL: self.callback, **env}, build_id)
        self.client.create_pod(self.k.jobs_namespace, pod)

    def create_pool(self, name: str, token: str) -> None:
        self.create(name, "pool", {ENV_POOL: name, ENV_TOKEN: token})

    def delete(self, name: str) -> None:
        self.client.delete_pod(self.k.jobs_namespace, name)

    def get(self, name: str) -> dict | None:
        return self.client.get_pod(self.k.jobs_namespace, name)

    def _own(self, role: str | None = None) -> list[dict]:
        selector = {OWNER_LABEL: self.k.pod_uid, **({ROLE_LABEL: role} if role else {})}
        return self.client.list_pods(self.k.jobs_namespace, selector)

    def list_pool(self) -> dict[str, str]:
        """{name: phase} of this service's pool pods that are not being deleted."""
        return {p["metadata"]["name"]: (p.get("status") or {}).get("phase") or "Pending"
                for p in self._own("pool") if not p["metadata"].get("deletionTimestamp")}

    def sweep(self) -> int:
        """Delete the build pods a previous run of this compiler pod left behind, and the finished
        pods of any replica (without an ownerReference across namespaces nothing else collects a
        pod whose compiler pod is gone; its ``activeDeadlineSeconds`` has ended it by then)."""
        leftovers = {p["metadata"]["name"] for p in self._own()}
        leftovers |= self.sweep_finished(delete=False)
        for name in sorted(leftovers):
            self.delete(name)
        return len(leftovers)

    def sweep_finished(self, delete: bool = True) -> set[str]:
        """The release's build, pool and probe pods that have ended (deleted unless ``delete`` is off)."""
        release = {**COMPONENT, **self.k.build_labels}
        done = {p["metadata"]["name"] for p in self.client.list_pods(self.k.jobs_namespace, release)
                if (p.get("status") or {}).get("phase") in FINISHED}
        for name in sorted(done) if delete else ():
            self.delete(name)
        return done


def _terminated_reason(status: dict) -> str:
    for container in status.get("containerStatuses") or []:
        reason = ((container.get("state") or {}).get("terminated") or {}).get("reason")
        if reason:
            return reason
    return ""


def pod_problem(pod: dict | None) -> tuple[str, bool] | None:
    """(explanation, timed_out) when a pod ended or vanished without posting back; else None."""
    if pod is None:
        return "the build pod disappeared before it posted a result", False
    status = pod.get("status") or {}
    if status.get("phase") not in ("Failed", "Succeeded"):
        return None
    reason = status.get("reason") or _terminated_reason(status) or status["phase"]
    message = f": {status['message']}" if status.get("message") else ""
    return f"the build pod ended without a result ({reason}{message})", reason == "DeadlineExceeded"


def describe(pod: dict | None) -> str:
    """Phase and, while unscheduled, the scheduler's message."""
    status = (pod or {}).get("status") or {}
    text = status.get("phase") or "unknown"
    for cond in status.get("conditions") or []:
        if cond.get("type") == "PodScheduled" and cond.get("status") == "False":
            text += f", not scheduled: {cond.get('message') or cond.get('reason')}"
    return text


def _failure(started: float, text: str, timed_out: bool) -> RunResult:
    duration = int((time.monotonic() - started) * 1000)
    return RunResult(None if timed_out else -1, duration, f"[sandbox k8s] {text}\n", timed_out)


class K8sSandbox(Sandbox):
    def __init__(self, cfg: Config, k: K8sConfig, client: KubeClient):
        super().__init__("k8s")
        self.cfg, self.k = cfg, k
        self.pods = Pods(client, cfg, k)
        self.broker = Broker()
        self.pool = Pool(k.pool, k.pool_max_idle, self.pods.create_pool, self.pods.delete,
                         self.pods.list_pool)
        self.fence = Fence(k.jobs_namespace)
        self.selftest = NetworkSelfTest(client, cfg, k, self.fence, self.pods.sweep_finished)
        self.server = None

    @property
    def available(self) -> bool:
        """Jobs run only while the network self-test says the fence holds."""
        return self.fence.passed

    @property
    def reason(self) -> str:
        return self.fence.reason

    def start(self) -> None:
        """Sweep leftovers, open the internal port, start the pool and the network self-test."""
        try:
            log.info("swept %d leftover build pods", self.pods.sweep())
        except KubeError as exc:
            log.warning("start-up sweep failed: %s", exc)
        self.server = internal.serve(self.cfg.host, self.cfg.internal_port, self.broker, self.pool,
                                     self.cfg.max_body_mb * 1024 * 1024)
        self.pods.callback = callback_url(self.k.pod_ip, self.server.server_address[1])
        self.pool.start()
        self.selftest.start()
        log.info("sandbox k8s: build pods in namespace %s call back to %s; pool of %d",
                 self.k.jobs_namespace, self.pods.callback, self.k.pool)

    def stop(self) -> None:
        self.selftest.stop()
        self.pool.stop()
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()

    def health_info(self) -> dict:
        return {"pool": self.pool.status(), "network": self.fence.info()}

    def argv(self, workdir: Path, cmd: list[str], limits: Limits) -> tuple[list[str], dict, str]:
        raise RuntimeError("sandbox k8s runs every command in a build pod (use run)")

    def run(self, workdir: Path, cmd: list[str], limits: Limits, max_output: int) -> RunResult:
        if self.server is None:
            raise RuntimeError("sandbox k8s is not started")
        if not self.available:
            raise RuntimeError(self.reason)
        roots = {"work": workdir, "home": project_home(workdir)}
        started = time.monotonic()
        build = self.broker.open(cmd, limits, max_output, roots["work"], roots["home"])
        pod = None
        try:
            pod = self.pool.hand_over(build)
            if pod:
                self.broker.revoke_input(build)
            else:
                pod = f"sqa-build-{build.id}"
                self.pods.create(pod, "build", {ENV_BUILD: build.id, ENV_TOKEN: build.input_token}, build.id)
            return self._await(build, pod, limits, started, max_output, roots)
        except KubeError as exc:
            raise RuntimeError(f"sandbox k8s: {exc}") from exc
        finally:
            self.broker.close(build)
            if pod:
                self.pool.release(pod)
                try:
                    self.pods.delete(pod)
                except KubeError as exc:
                    log.warning("cannot delete build pod %s: %s", pod, exc)

    def _status(self, pod: str) -> dict | None:
        try:
            return self.pods.get(pod)
        except KubeError as exc:
            log.warning("cannot read build pod %s: %s", pod, exc)
            return {}

    def _await(self, build: Build, pod: str, limits: Limits, started: float, max_output: int,
               roots: dict[str, Path]) -> RunResult:
        allowed = limits.timeout + GRACE
        while True:
            remaining = started + allowed - time.monotonic()
            if build.done.wait(max(0.0, min(POD_CHECK, remaining))):
                return self._finish(build, started, max_output, roots)
            status = self._status(pod)
            problem = pod_problem(status)
            if build.done.is_set():
                continue
            if problem:
                return _failure(started, problem[0], problem[1])
            if remaining <= 0:
                text = f"the build pod did not post a result within {allowed:g} s ({describe(status)})"
                return _failure(started, text, True)

    @staticmethod
    def _finish(build: Build, started: float, max_output: int, roots: dict[str, Path]) -> RunResult:
        if build.error:
            return _failure(started, build.error, False)
        apply_output(build, roots)
        result = build.result
        timed_out = result["timed_out"]
        return RunResult(None if timed_out else result["exit_code"], result["duration_ms"],
                         result["output"][-max_output:], timed_out)


def _check_rights(client: KubeClient, k: K8sConfig) -> None:
    """ValueError unless build pods go to a namespace of their own, where the ServiceAccount may
    manage pods, and the ServiceAccount may not create pods beside the app (ADR 4 "The fence")."""
    if k.jobs_namespace == k.namespace:
        raise ValueError(f"COMPILER_K8S_JOBS_NAMESPACE is the compiler's own namespace {k.namespace}; "
                         "build pods need a namespace that holds nothing else")
    denied = [verb for verb in VERBS if not client.allowed(k.jobs_namespace, verb)]
    if denied:
        verbs = "/".join(denied)
        raise ValueError(f"the ServiceAccount may not {verbs} pods in namespace {k.jobs_namespace}")
    if client.allowed(k.namespace, "create"):
        raise ValueError(f"the ServiceAccount may create pods in its own namespace {k.namespace}, so a "
                         "takeover of the service could start pods beside the app's Secret and data; "
                         "grant pod rights in the jobs namespace only")


def probe(cfg: Config) -> Sandbox:
    """Mode k8s if the settings are complete and the ServiceAccount may manage pods; else unavailable."""
    try:
        k = load_k8s()
        if k.missing():
            raise ValueError("not set: " + ", ".join(k.missing()))
        client = kube.in_cluster()
        _check_rights(client, k)
    except (ValueError, KubeError) as exc:
        reason = K8S_REQUIRED.format(exc)
        log.error(reason)
        return Sandbox(UNAVAILABLE, reason)
    log.info("sandbox: k8s (jobs namespace %s, image %s)", k.jobs_namespace, k.image)
    return K8sSandbox(cfg, k, client)
