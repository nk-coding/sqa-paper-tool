"""A fake Kubernetes API for the compile service's mode k8s (stdlib http.server, in-process).

It records the pods the service creates and deletes, answers SelfSubjectAccessReviews from a set of
allowed verbs in a set of namespaces (the jobs namespace) and, standing in for the kubelet, runs
each created pod's command (``python3 -m sqa_compiler.runner``) as a local subprocess with the
pod's environment, so a build makes the full round trip: service → API → runner → internal port →
warm directory.
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

COMPILER = Path(__file__).resolve().parents[2] / "compiler"
sys.path.insert(0, str(COMPILER))

from sqa_compiler import config, kube, netcheck, sandbox  # noqa: E402

TOKEN = "fake-service-account-token"
POD_IP = "127.0.0.1"
POD_UID = "6f1c2d3e-0000-4000-8000-00000000c0de"
CHART_LABELS = {"app.kubernetes.io/component": "compiler-build", "app.kubernetes.io/instance": "papers",
                "app.kubernetes.io/name": "sqa-paper-tool"}
ALL_VERBS = ("create", "get", "list", "delete")
JOBS_NAMESPACE = "papers-jobs"


class FakeCluster:
    def __init__(self, root: Path, allowed: tuple[str, ...] = ALL_VERBS, kubelet: bool = True,
                 namespaces: tuple[str, ...] = (JOBS_NAMESPACE,)):
        self.root, self.allowed, self.kubelet = root, set(allowed), kubelet
        self.namespaces = set(namespaces)   # where the ServiceAccount has its rights
        self.pods: dict[str, dict] = {}
        self.created: list[dict] = []
        self.deleted: list[str] = []
        self.procs: dict[str, subprocess.Popen] = {}
        self.extra_path = ""          # prepended to PATH of every runner (fake TeX tools)
        self.lock = threading.Lock()
        handler = type("FakeApiHandler", (_Handler,), {"cluster": self})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        (root / "sa-token").write_text(TOKEN)

    def client(self) -> kube.KubeClient:
        return kube.KubeClient(f"http://127.0.0.1:{self.server.server_address[1]}", self.root / "sa-token")

    def close(self) -> None:
        for proc in list(self.procs.values()):
            proc.kill()
        self.server.shutdown()
        self.server.server_close()

    def names(self, role: str) -> list[str]:
        """Names of the created pods with this build role, in creation order."""
        return [p["metadata"]["name"] for p in self.created
                if p["metadata"]["labels"].get("sqa-paper-tool/build-role") == role]

    def env(self, name: str) -> dict[str, str]:
        pod = next(p for p in self.created if p["metadata"]["name"] == name)
        return {e["name"]: e["value"] for e in pod["spec"]["containers"][0]["env"]}

    def set_status(self, name: str, **status) -> None:
        with self.lock:
            if name in self.pods:
                self.pods[name]["status"].update(status)

    def wait_for(self, check, timeout: float = 20.0):
        """Poll ``check()`` until it is truthy; its value."""
        give_up = time.monotonic() + timeout
        while time.monotonic() < give_up:
            value = check()
            if value:
                return value
            time.sleep(0.05)
        raise AssertionError("condition not reached in time")

    # -- the API --------------------------------------------------------------------------------

    def create(self, pod: dict) -> dict:
        pod = json.loads(json.dumps(pod))
        pod["status"] = {"phase": "Pending"}
        name = pod["metadata"]["name"]
        with self.lock:
            self.pods[name] = pod
            self.created.append(pod)
        if self.kubelet:
            self._start(name, pod)
        return pod

    def delete(self, name: str) -> bool:
        with self.lock:
            pod = self.pods.pop(name, None)
            proc = self.procs.pop(name, None)
        if proc is not None:
            proc.kill()
        if pod is not None:
            self.deleted.append(name)
        return pod is not None

    def listed(self, selector: str) -> list[dict]:
        wanted = dict(part.split("=", 1) for part in selector.split(",") if part)
        with self.lock:
            return [p for p in self.pods.values()
                    if all(p["metadata"]["labels"].get(k) == v for k, v in wanted.items())]

    def _start(self, name: str, pod: dict) -> None:
        """The kubelet: run the pod's command with its environment, record its phase."""
        home = self.root / "pods" / name
        env = {"PATH": self.extra_path + os.environ["PATH"], "PYTHONPATH": str(COMPILER),
               "PYTHONDONTWRITEBYTECODE": "1", "COMPILER_RUNNER_WORK": str(home / "work"),
               "COMPILER_RUNNER_HOME": str(home / "home")}
        env.update({e["name"]: e["value"] for e in pod["spec"]["containers"][0]["env"]})
        home.mkdir(parents=True)
        command = [sys.executable, *pod["spec"]["containers"][0]["command"][1:]]
        with (home / "log").open("wb") as log:
            proc = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT)
        self.procs[name] = proc
        self.set_status(name, phase="Running")

        def reap() -> None:
            code = proc.wait()
            self.set_status(name, phase="Succeeded" if code == 0 else "Failed",
                            containerStatuses=[{"state": {"terminated": {"exitCode": code}}}])

        threading.Thread(target=reap, daemon=True).start()


class _Handler(BaseHTTPRequestHandler):
    cluster: FakeCluster
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:
        pass

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length) or b"{}") if length else {}

    def _dispatch(self, method: str) -> None:
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            self._send(401, {"message": "Unauthorized"})
            return
        url = urllib.parse.urlsplit(self.path)
        parts = url.path.strip("/").split("/")
        cluster = self.cluster
        if url.path == "/apis/authorization.k8s.io/v1/selfsubjectaccessreviews" and method == "POST":
            attributes = self._body()["spec"]["resourceAttributes"]
            allowed = attributes["verb"] in cluster.allowed and attributes["namespace"] in cluster.namespaces
            self._send(201, {"status": {"allowed": allowed}})
        elif parts[:2] == ["api", "v1"] and len(parts) == 5 and method == "POST":
            self._send(201, cluster.create(self._body()))
        elif parts[:2] == ["api", "v1"] and len(parts) == 5:
            selector = urllib.parse.parse_qs(url.query).get("labelSelector", [""])[0]
            self._send(200, {"kind": "PodList", "items": cluster.listed(selector)})
        elif len(parts) == 6 and method == "GET":
            pod = cluster.pods.get(parts[5])
            self._send(200, pod) if pod else self._send(404, {"message": "not found"})
        elif len(parts) == 6 and method == "DELETE":
            found = cluster.delete(parts[5])
            self._send(200, {}) if found else self._send(404, {"message": "not found"})
        else:
            self._send(404, {"message": "no such route"})

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")


def closed_port() -> int:
    """A local TCP port nothing listens on (bound once, then released)."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def configure(tmp_path: Path, monkeypatch, cluster: FakeCluster | None, selftest: bool = False,
              **env: str) -> None:
    """The compiler pod's environment for mode k8s, and the fake API as the in-cluster client. The
    network self-test's targets (the service's port 8060, the API) are closed local ports; unless
    ``selftest``, the self-test is not run and the fence holds at once (its own guards run it)."""
    settings = {
        "COMPILER_WORK_ROOT": str(tmp_path / "warm"), "COMPILER_HOST": "127.0.0.1",
        "COMPILER_SANDBOX": "k8s", "COMPILER_INTERNAL_PORT": "0", "COMPILER_POD_NAME": "papers-compiler-0",
        "COMPILER_POD_NAMESPACE": "papers", "COMPILER_K8S_JOBS_NAMESPACE": JOBS_NAMESPACE,
        "COMPILER_POD_IP": POD_IP, "COMPILER_POD_UID": POD_UID, "COMPILER_PORT": str(closed_port()),
        "KUBERNETES_SERVICE_HOST": "127.0.0.1", "KUBERNETES_SERVICE_PORT": str(closed_port()),
        "COMPILER_K8S_IMAGE": "registry.example/sqa/compiler@sha256:" + "0" * 64,
        "COMPILER_K8S_BUILD_LABELS": json.dumps(CHART_LABELS), "COMPILER_K8S_POOL": "0",
        "COMPILER_MAX_TIMEOUT": "60", **env,
    }
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    if cluster is not None:
        monkeypatch.setattr(kube, "in_cluster", cluster.client)
    if not selftest:
        monkeypatch.setattr(netcheck.NetworkSelfTest, "start",
                            lambda self: self.fence.record(netcheck.Outcome("closed", "not run")))


def probe(tmp_path: Path) -> sandbox.Sandbox:
    cfg = config.load()
    return sandbox.probe(cfg.sandbox, tmp_path / ".probe", cfg)


@contextlib.contextmanager
def k8s_service(tmp_path: Path, monkeypatch, kubelet: bool = True, **env: str) -> Iterator[tuple]:
    """A started mode-k8s sandbox on a fake cluster: yields ``(cluster, sandbox)``."""
    cluster = FakeCluster(tmp_path, kubelet=kubelet)
    configure(tmp_path, monkeypatch, cluster, **env)
    box = probe(tmp_path)
    assert box.mode == "k8s", box.reason
    box.start()
    try:
        yield cluster, box
    finally:
        box.stop()
        cluster.close()


def limits(timeout: int = 30) -> sandbox.Limits:
    return sandbox.Limits(timeout=timeout, mem_mb=4096, cpu_seconds=60, fsize_mb=64, nproc=4096)


def project(tmp_path: Path, pid: str, files: dict[str, bytes]) -> Path:
    """A warm project directory with ``files``; its work directory."""
    work = tmp_path / "warm" / pid / "work"
    for rel, data in files.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_bytes(data)
    (work / "sqa-out").mkdir(parents=True, exist_ok=True)
    return work


def internal_call(url: str, token: str, body: bytes | None = None) -> tuple[int, bytes]:
    """A request to the service's internal port as a build pod makes it: (status, body)."""
    req = urllib.request.Request(url, data=body, method="POST" if body is not None else "GET")
    req.add_header("Authorization", f"Bearer {token}")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
