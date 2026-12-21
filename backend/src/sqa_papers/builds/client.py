"""HTTP client for the compile service (``compiler/sqa_compiler/server.py`` documents the API).

Only files whose hash differs from what the service's warm directory holds are sent; if the warm
directory changed meanwhile (eviction, restart, a concurrent build) the service answers 409 with
the missing paths and the request is repeated once with those.
"""

from __future__ import annotations

import hashlib
import io
import json
import tarfile

import httpx

from ..config import settings

REQUEST_MEMBER = ".sqa-request.json"


class CompilerError(Exception):
    """The compile service is unreachable or answered something unusable."""


NOT_CONFIGURED = ("Compiling is not available on this server: no compile service is configured "
                  "(COMPILER_URL is empty).")


class Busy(CompilerError):
    """The service declined a background (position) build for now: no free slot (429)."""


def manifest_of(sources: dict[str, bytes]) -> dict[str, str]:
    return {path: hashlib.sha256(data).hexdigest() for path, data in sources.items()}


def request_tar(request: dict, files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, data in [(REQUEST_MEMBER, json.dumps(request).encode("utf-8")), *files.items()]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def read_result_tar(body: bytes) -> tuple[dict, dict[str, bytes]]:
    try:
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:*") as tar:
            members = {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}
        result = json.loads(members.pop("result.json"))
    except (tarfile.TarError, KeyError, ValueError) as exc:
        raise CompilerError(f"unreadable compiler response: {exc}") from exc
    return result, members


def _client(timeout: float) -> httpx.Client:
    if not settings.compiler_url:
        raise CompilerError(NOT_CONFIGURED)
    return httpx.Client(base_url=settings.compiler_url, timeout=httpx.Timeout(timeout, connect=5.0))


def _warm_manifest(client: httpx.Client, project_id: str) -> dict[str, str]:
    try:
        resp = client.get(f"/projects/{project_id}/manifest")
        return resp.json().get("files", {}) if resp.status_code == 200 else {}
    except (httpx.HTTPError, ValueError):
        return {}


def _post(project_id: str, action: str, request: dict, sources: dict[str, bytes],
          timeout: float) -> httpx.Response:
    manifest = manifest_of(sources)
    request = {**request, "manifest": manifest}
    try:
        with _client(timeout) as client:
            warm = _warm_manifest(client, project_id)
            send = [p for p, sha in manifest.items() if warm.get(p) != sha]
            for _attempt in range(2):
                body = request_tar(request, {p: sources[p] for p in send})
                resp = client.post(f"/projects/{project_id}/{action}", content=body,
                                   headers={"Content-Type": "application/x-tar"})
                if resp.status_code != 409:
                    break
                send = [p for p in resp.json().get("missing", []) if p in sources]
    except httpx.HTTPError as exc:
        raise CompilerError(f"compile service unavailable: {type(exc).__name__}: {exc}") from exc
    if resp.status_code == 429 and request.get("background"):
        raise Busy(_refusal(resp))
    if resp.status_code != 200:
        raise CompilerError(_refusal(resp))
    return resp


def _refusal(resp: httpx.Response) -> str:
    """The service's own explanation (sandbox unavailable, engine disabled, bad name) if it sent one."""
    try:
        detail = resp.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    if isinstance(detail, str) and detail:
        return f"compile service refused ({resp.status_code}): {detail[:1000]}"
    return f"compile service answered {resp.status_code}: {resp.text[:500]}"


def compile(project_id: str, engine: str, main: str, sources: dict[str, bytes],
            timeout: int, background: bool = False) -> tuple[dict, dict[str, bytes]]:
    """Run latexmk remotely; returns (result, {output.pdf, output.synctex.gz, output.log, output.blg,
    output.aux (its ``\\bibcite`` lines), output.bbl (biblatex), output.sqapos}).
    ``background``: a low-priority position build that the service may decline (``Busy``)."""
    request = {"engine": engine, "main": main, "timeout": timeout}
    if background:
        request["background"] = True
    resp = _post(project_id, "compile", request, sources, timeout + 30)
    return read_result_tar(resp.content)


def wordcount(project_id: str, main: str, sources: dict[str, bytes], timeout: int = 30) -> dict:
    resp = _post(project_id, "wordcount", {"main": main, "timeout": timeout}, sources, timeout + 30)
    try:
        return resp.json()
    except ValueError as exc:
        raise CompilerError("unreadable wordcount response") from exc
