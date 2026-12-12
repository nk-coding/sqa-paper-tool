"""A minimal Kubernetes API client (stdlib only) for mode k8s: pods and SelfSubjectAccessReview.

In a pod it reads the ServiceAccount token and CA from ``/var/run/secrets/kubernetes.io/serviceaccount``
and the API address from ``KUBERNETES_SERVICE_HOST``/``KUBERNETES_SERVICE_PORT`` (the kubelet sets
them even with ``enableServiceLinks: false``; the compiler pod has no DNS). The token is read again
for every request: projected tokens are rotated by the kubelet.
"""

from __future__ import annotations

import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SERVICE_ACCOUNT = Path("/var/run/secrets/kubernetes.io/serviceaccount")
TIMEOUT = 15
# No proxy from the environment: the API server is inside the cluster.
_OPENER_HANDLERS = (urllib.request.ProxyHandler({}),)


class KubeError(Exception):
    """An API call failed: ``status`` is the HTTP status, 0 when the API could not be reached."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _message(exc: urllib.error.HTTPError) -> str:
    try:
        body = json.loads(exc.read() or b"{}")
    except (ValueError, OSError):
        body = {}
    return f"Kubernetes API {exc.code}: {body.get('message') or exc.reason}"


class KubeClient:
    def __init__(self, base_url: str, token_file: Path, ca_file: Path | None = None):
        self.base_url = base_url.rstrip("/")
        self.token_file = token_file
        context = ssl.create_default_context(cafile=str(ca_file)) if ca_file else None
        handlers = [*_OPENER_HANDLERS, urllib.request.HTTPSHandler(context=context)]
        self._opener = urllib.request.build_opener(*handlers)

    def request(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base_url + path, data=data, method=method)
        try:
            token = self.token_file.read_text("utf-8").strip()
        except OSError as exc:
            raise KubeError(0, f"no ServiceAccount token: {exc}") from exc
        req.add_header("Authorization", f"Bearer {token}")
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with self._opener.open(req, timeout=TIMEOUT) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            raise KubeError(exc.code, _message(exc)) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise KubeError(0, f"Kubernetes API unreachable at {self.base_url}: {exc}") from exc
        try:
            return json.loads(raw or b"{}")
        except ValueError as exc:
            raise KubeError(0, f"Kubernetes API answered no JSON: {exc}") from exc

    @staticmethod
    def _pods(namespace: str, name: str = "") -> str:
        path = f"/api/v1/namespaces/{urllib.parse.quote(namespace, safe='')}/pods"
        return f"{path}/{urllib.parse.quote(name, safe='')}" if name else path

    def create_pod(self, namespace: str, manifest: dict) -> dict:
        return self.request("POST", self._pods(namespace), manifest)

    def get_pod(self, namespace: str, name: str) -> dict | None:
        try:
            return self.request("GET", self._pods(namespace, name))
        except KubeError as exc:
            if exc.status == 404:
                return None
            raise

    def list_pods(self, namespace: str, labels: dict[str, str]) -> list[dict]:
        selector = ",".join(f"{key}={value}" for key, value in sorted(labels.items()))
        query = urllib.parse.urlencode({"labelSelector": selector})
        return self.request("GET", f"{self._pods(namespace)}?{query}").get("items") or []

    def delete_pod(self, namespace: str, name: str) -> None:
        """Delete a pod; one that is already gone is fine."""
        try:
            self.request("DELETE", self._pods(namespace, name))
        except KubeError as exc:
            if exc.status != 404:
                raise

    def allowed(self, namespace: str, verb: str, resource: str = "pods") -> bool:
        """SelfSubjectAccessReview: may this ServiceAccount ``verb`` ``resource`` in ``namespace``?"""
        review = {
            "apiVersion": "authorization.k8s.io/v1", "kind": "SelfSubjectAccessReview",
            "spec": {"resourceAttributes": {"namespace": namespace, "verb": verb, "resource": resource}},
        }
        answer = self.request("POST", "/apis/authorization.k8s.io/v1/selfsubjectaccessreviews", review)
        return (answer.get("status") or {}).get("allowed") is True


def in_cluster() -> KubeClient:
    """The client for the pod this process runs in; KubeError when it does not run in one."""
    host = os.environ.get("KUBERNETES_SERVICE_HOST", "").strip()
    port = os.environ.get("KUBERNETES_SERVICE_PORT", "").strip() or "443"
    if not host:
        raise KubeError(0, "KUBERNETES_SERVICE_HOST is not set: the service does not run in a pod")
    token, ca = SERVICE_ACCOUNT / "token", SERVICE_ACCOUNT / "ca.crt"
    if not token.is_file() or not ca.is_file():
        raise KubeError(0, f"no ServiceAccount token/CA under {SERVICE_ACCOUNT} "
                           "(automountServiceAccountToken must be on for the compiler pod)")
    host = f"[{host}]" if ":" in host else host
    return KubeClient(f"https://{host}:{port}", token, ca)
