"""The network self-test of mode k8s (ADR 4 "The fence"): is NetworkPolicy enforced in the jobs
namespace?

At start-up and then hourly the relay starts a probe pod (``netprobe.py``) in the jobs namespace,
labelled like a build pod, which tries to reach the relay's own port 8060 and the Kubernetes API.
Neither may answer a build pod. The pod's exit code is the verdict; ``Fence`` turns verdicts into the
sandbox's availability::

    pending ──closed──▶ closed (jobs run) ──open──▶ open (every job refused) ──closed──▶ closed
       │                   │ inconclusive: stays closed, retried soon
       └─inconclusive / open: refused, retried soon

``open`` means a forbidden connection succeeded: the CNI does not enforce the policies (or they are
missing), so every job is refused until a later probe passes. ``inconclusive`` (the pod was not
scheduled, failed otherwise or did not finish in time) proves nothing either way: before the first
pass it keeps jobs refused (fail closed); after a conclusive verdict that verdict stands. Not ``closed`` is
retried every ``RETRY`` seconds, ``closed`` every ``INTERVAL``.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import threading
import time
from dataclasses import dataclass

from . import build_pod
from .config import Config, K8sConfig
from .kube import KubeClient, KubeError
from .netprobe import ENV_TARGETS, OPEN_EXIT

log = logging.getLogger("sqa_compiler.netcheck")
ROLE = "probe"
COMMAND = ["python3", "-m", "sqa_compiler.netprobe"]
INTERVAL = 3600.0       # seconds between self-tests while the fence holds
RETRY = 300.0           # seconds until the next try after an open or inconclusive verdict
POD_TIMEOUT = 120.0     # seconds a probe pod may take from creation to its exit
POLL = 2.0
DEADLINE = 60           # activeDeadlineSeconds of the probe pod once it runs
RESOURCES = {"requests": {"cpu": "10m", "memory": "32Mi", "ephemeral-storage": "16Mi"},
             "limits": {"memory": "128Mi", "ephemeral-storage": "64Mi"}}
PENDING = ("the network self-test has not passed yet: compiling waits until a probe pod in namespace {} "
           "shows that NetworkPolicy keeps build pods away from the relay and the Kubernetes API")
OPEN = ("NetworkPolicy is NOT enforced in namespace {}: a probe pod reached {}. Every compile is refused "
        "until a later self-test passes (the CNI must enforce the chart's policies; ADR 4 \"The fence\").")
UNKNOWN = ("the network self-test did not complete ({}); compiling stays refused until a probe pod in "
           "namespace {} shows that NetworkPolicy is enforced")


@dataclass(frozen=True)
class Outcome:
    state: str      # closed | open | inconclusive
    detail: str


def targets(cfg: Config, k: K8sConfig, env: dict | None = None) -> list[list]:
    """What a build pod must never reach: the relay's backend port and the Kubernetes API (the
    address every pod is given in KUBERNETES_SERVICE_HOST)."""
    env = os.environ if env is None else env
    found = [[f"relay port {cfg.port}", k.pod_ip, cfg.port]]
    host = (env.get("KUBERNETES_SERVICE_HOST") or "").strip()
    if host:
        found.append(["the Kubernetes API", host, int(env.get("KUBERNETES_SERVICE_PORT") or 443)])
    return found


def manifest(cfg: Config, k: K8sConfig, name: str, probe_targets: list[list]) -> dict:
    """A build pod's manifest (same labels, namespace, image and security fields) with the probe's
    command, small resources and a short deadline."""
    pod = build_pod.manifest(cfg, k, name, ROLE, {ENV_TARGETS: json.dumps(probe_targets)})
    spec = pod["spec"]
    spec["activeDeadlineSeconds"] = DEADLINE
    container = spec["containers"][0]
    container.update(name="probe", command=COMMAND, resources=RESOURCES)
    return pod


def _exit_code(pod: dict) -> int | None:
    for container in (pod.get("status") or {}).get("containerStatuses") or []:
        code = ((container.get("state") or {}).get("terminated") or {}).get("exitCode")
        if code is not None:
            return int(code)
    return None


def outcome(pod: dict | None, probe_targets: list[list], timed_out: bool = False) -> Outcome | None:
    """The verdict on a probe pod's state; None while it may still finish."""
    if pod is None:
        return Outcome("inconclusive", "the probe pod disappeared")
    phase = (pod.get("status") or {}).get("phase")
    code = _exit_code(pod)
    if phase == "Succeeded" and code in (0, None):
        return Outcome("closed", "no forbidden address answered")
    if code == OPEN_EXIT:
        return Outcome("open", " or ".join(f"{label} ({host}:{port})" for label, host, port in probe_targets))
    if phase == "Failed":
        reason = (pod.get("status") or {}).get("reason") or f"exit code {code}"
        return Outcome("inconclusive", f"the probe pod failed: {reason}")
    if timed_out:
        return Outcome("inconclusive", f"the probe pod did not finish within {POD_TIMEOUT:g} s ({phase})")
    return None


class Fence:
    """The latest verdict and what it means for jobs."""

    def __init__(self, namespace: str):
        self.namespace = namespace
        self.state = "pending"
        self.passed = False
        self.detail = ""
        self.checked: float | None = None   # time.time() of the last verdict
        self._lock = threading.Lock()

    def record(self, result: Outcome) -> float:
        """Take a verdict; the seconds until the next self-test."""
        with self._lock:
            self.checked = time.time()
            if result.state == "closed":
                self.state, self.passed, self.detail = "closed", True, ""
            elif result.state == "open":
                self.state, self.passed, self.detail = "open", False, result.detail
            elif self.state == "pending" or self.state == "inconclusive":
                self.state, self.detail = "inconclusive", result.detail  # an open or closed verdict stands
            return INTERVAL if result.state == "closed" else RETRY

    @property
    def reason(self) -> str:
        if self.passed:
            return ""
        if self.state == "open":
            return OPEN.format(self.namespace, self.detail)
        if self.state == "inconclusive":
            return UNKNOWN.format(self.detail, self.namespace)
        return PENDING.format(self.namespace)

    def info(self) -> dict:
        return {"state": self.state, "enforced": self.passed, "checked": self.checked}


class NetworkSelfTest:
    """Runs probe pods through the Kubernetes API and feeds their verdicts to a ``Fence``."""

    def __init__(self, client: KubeClient, cfg: Config, k: K8sConfig, fence: Fence, sweep=None):
        self.client, self.cfg, self.k, self.fence = client, cfg, k, fence
        self.sweep = sweep              # called before each self-test (finished pods of the release)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def run_once(self) -> Outcome:
        probe_targets = targets(self.cfg, self.k)
        name = f"sqa-netprobe-{secrets.token_hex(6)}"
        try:
            self.client.create_pod(self.k.jobs_namespace, manifest(self.cfg, self.k, name, probe_targets))
        except KubeError as exc:
            return Outcome("inconclusive", f"cannot create the probe pod: {exc}")
        try:
            return self._await(name, probe_targets)
        finally:
            try:
                self.client.delete_pod(self.k.jobs_namespace, name)
            except KubeError as exc:
                log.warning("cannot delete probe pod %s: %s", name, exc)

    def _await(self, name: str, probe_targets: list[list]) -> Outcome:
        give_up = time.monotonic() + POD_TIMEOUT
        while True:
            try:
                pod = self.client.get_pod(self.k.jobs_namespace, name)
            except KubeError as exc:
                log.warning("cannot read probe pod %s: %s", name, exc)
                pod = {}
            result = outcome(pod, probe_targets, time.monotonic() >= give_up)
            if result is not None:
                return result
            if self._stop.wait(POLL):
                return Outcome("inconclusive", "the service is stopping")

    def check(self) -> float:
        """One self-test: its verdict recorded and logged; the seconds until the next."""
        if self.sweep is not None:
            try:
                self.sweep()
            except KubeError as exc:
                log.warning("sweep of finished pods failed: %s", exc)
        result = self.run_once()
        delay = self.fence.record(result)
        level = logging.INFO if result.state == "closed" else logging.ERROR
        log.log(level, "network self-test: %s (%s)", result.state, self.fence.reason or result.detail)
        return delay

    def _loop(self) -> None:
        while not self._stop.is_set():
            delay = self.check()
            self._stop.wait(delay)

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="sqa-netcheck", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=30)
