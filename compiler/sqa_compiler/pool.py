"""The pod pool (mode k8s): build pods created in advance, each serving exactly one build.

A pool pod starts with a claim token in its environment and long-polls
``GET /internal/pool/<pod>/claim``; the service answers after at most ``claim_wait`` seconds with 204
(poll again) or with a build's payload. The claim token works until a build is handed out, then never
again. A pool pod's states::

    starting ──first poll──▶ idle ──hand_over──▶ claimed ──payload delivered──▶ (build runs)
       │                      │                                                   │
       └──── older than max_idle, failed or gone: deleted ◀──── released by the build (deleted)

``tick`` (every ``interval`` seconds and right after a hand-over) forgets failed and vanished pods,
deletes idle ones past ``max_idle`` and strays, and creates pods until ``size`` are unclaimed, never
more.
"""

from __future__ import annotations

import logging
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .broker import Build, mint, token_ok
from .kube import KubeError

log = logging.getLogger("sqa_compiler.pool")
CLAIM_WAIT = 55.0   # seconds a claim long-poll is held open at most
INTERVAL = 10.0     # seconds between pool checks


@dataclass(eq=False)
class PoolPod:
    name: str
    token: str
    created: float = field(default_factory=time.monotonic)
    polling: int = 0               # claim requests waiting right now
    seen: bool = False             # has polled at least once (running and connected)
    build: Build | None = None     # handed out: the pod belongs to this build
    delivered: bool = False


class Pool:
    def __init__(self, size: int, max_idle: int, create: Callable[[str, str], None],
                 delete: Callable[[str], None], list_phases: Callable[[], dict[str, str]]):
        """``create(name, claim_token)``, ``delete(name)`` and ``list_phases()`` ({name: phase} of
        this service's pool pods that are not being deleted) talk to Kubernetes."""
        self.size, self.max_idle = size, max_idle
        self._create, self._delete, self._list = create, delete, list_phases
        self.claim_wait, self.interval = CLAIM_WAIT, INTERVAL
        self._pods: dict[str, PoolPod] = {}
        self._cond = threading.Condition()
        self._wake = threading.Event()
        self._ticking = threading.Lock()  # one tick at a time: a tick's list must see its creates
        self._stopped = False
        self._thread: threading.Thread | None = None

    def status(self) -> dict:
        with self._cond:
            free = [p for p in self._pods.values() if p.build is None]
        return {"wanted": self.size, "idle": sum(p.seen for p in free),
                "starting": sum(not p.seen for p in free)}

    def claim(self, name: str, token: str | None) -> bytes | None:
        """A pool pod's long-poll: the payload of the build handed to it, or None (204, poll again).
        PermissionError when the pod is unknown, the token wrong or a build already delivered."""
        with self._cond:
            pod = self._pods.get(name)
            if pod is None or pod.delivered or not token_ok(pod.token, token):
                raise PermissionError(name)
            if pod.build is None:
                pod.polling += 1
                pod.seen = True
                self._cond.wait_for(lambda: pod.build is not None or self._stopped
                                    or self._pods.get(name) is not pod, timeout=self.claim_wait)
                pod.polling -= 1
            if pod.build is None or pod.delivered:
                return None
            pod.delivered = True
            return pod.build.deliver()

    def hand_over(self, build: Build) -> str | None:
        """Give ``build`` to an idle pool pod whose claim is waiting right now; its name or None."""
        with self._cond:
            waiting = [p for p in self._pods.values() if p.build is None and p.polling > 0]
            if not waiting:
                return None
            pod = min(waiting, key=lambda p: p.created)
            pod.build = build
            self._cond.notify_all()
        self._wake.set()  # refill now
        return pod.name

    def release(self, name: str) -> None:
        """The build is over (its pod is deleted by the caller)."""
        with self._cond:
            self._pods.pop(name, None)
            self._cond.notify_all()

    def _sort_out(self, phases: dict[str, str]) -> list[str]:
        """Under the lock: forget failed, vanished and aged pods; return the pods to delete."""
        now, doomed = time.monotonic(), []
        for name, pod in list(self._pods.items()):
            if pod.build is not None:
                continue
            phase = phases.get(name)
            if phase is None or phase in ("Succeeded", "Failed") or now - pod.created > self.max_idle:
                del self._pods[name]
                doomed.append(name)
        doomed += [name for name in phases if name not in self._pods]  # strays, e.g. forgotten pods
        return doomed

    def tick(self) -> None:
        with self._ticking:
            self._tick()

    def _tick(self) -> None:
        try:
            phases = self._list()
        except KubeError as exc:
            log.warning("pool: cannot list pool pods: %s", exc)
            return
        with self._cond:
            doomed = self._sort_out(phases)
            free = sum(1 for p in self._pods.values() if p.build is None)
            new = [PoolPod(f"sqa-pool-{secrets.token_hex(8)}", mint())
                   for _ in range(max(0, self.size - free))]
            self._pods.update((p.name, p) for p in new)
            self._cond.notify_all()
        for name in doomed:
            self._call(self._delete, name)
        for pod in new:
            if not self._call(self._create, pod.name, pod.token):
                with self._cond:
                    self._pods.pop(pod.name, None)

    @staticmethod
    def _call(fn: Callable, *args) -> bool:
        try:
            fn(*args)
            return True
        except KubeError as exc:
            log.warning("pool: %s %s failed: %s", fn.__name__, args[0], exc)
            return False

    def _loop(self) -> None:
        while not self._stopped:
            self.tick()
            self._wake.wait(self.interval)
            self._wake.clear()

    def start(self) -> None:
        if self.size > 0 and self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="sqa-pool", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        with self._cond:
            self._stopped = True
            self._cond.notify_all()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=30)
