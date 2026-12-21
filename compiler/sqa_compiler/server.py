"""HTTP API of the compile service (internal network only; no auth — the backend is the only client).

    GET    /health                      200 {"ok": true, "sandbox": "bwrap|bwrap-proc|k8s|none", "engines":
                                        [...], "warning"?: set in sandbox none, "pool"?: {wanted, idle,
                                        starting} and "network": the self-test in sandbox k8s}; 503
                                        {"ok": false, "sandbox": "unavailable", "detail"} when the
                                        sandbox is required but cannot run (k8s: also while the
                                        network self-test has not passed, ``netcheck.py``)
    GET    /projects/<pid>/manifest     {"files": {path: sha256}} the warm directory holds unchanged
    POST   /projects/<pid>/compile      body application/x-tar: ".sqa-request.json"
                                        {"engine", "main", "manifest": {path: sha256}, "timeout"?,
                                        "background"?} + the changed files at their project paths
        200 application/x-tar  result.json {status: success|failed|timeout, exit_code, duration_ms,
                               sandbox, latexmk_output}, output.pdf, output.synctex.gz (paths
                               project-relative), output.log, output.blg, output.aux (its
                               bibcite lines), output.bbl (biblatex), output.sqapos (position
                               records of a shadow build; each only if produced)
        409 {"code": "missing", "missing": [paths]}  resend these files (nothing was compiled)
        422 {"code": "engine_disabled"}    lualatex without a sandbox (COMPILER_ALLOW_LUALATEX_UNSANDBOXED)
        503 {"code": "sandbox_unavailable", "detail"}  sandbox required but unavailable (fails closed)
    POST   /projects/<pid>/wordcount    same request tar ({"main", "manifest"}) → texcount JSON
                                        {words, headers, captions, math_inline, math_display, per_file}
    DELETE /projects/<pid>              drop the warm directory

Files not in the manifest are deleted before a run; one run per project at a time; at most
COMPILER_MAX_PARALLEL runs overall; least recently used warm directories are evicted. In sandbox
k8s the build pods talk to a second, internal server on COMPILER_INTERNAL_PORT (``internal.py``).

``"background": true`` (the backend's position builds) is low priority: it never waits. It runs only
when it leaves a slot free for ordinary builds (with one slot: when the service is idle), at most one
at a time, below normal CPU priority (``nice``); otherwise 429 ``busy`` and the backend retries later.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__, jobs
from .config import Config, load
from .sandbox import NO_SANDBOX_WARNING, UNAVAILABLE, Limits, Sandbox, probe
from .workspace import (
    Project,
    Registry,
    SyncError,
    parse_manifest,
    read_request_tar,
    safe_main,
    valid_project_id,
)

log = logging.getLogger("sqa_compiler")
_PATH_RE = re.compile(r"^/projects/([^/]+)(?:/(manifest|compile|wordcount))?/?$")


class Busy(Exception):
    pass


class Slots:
    """Compile slots: ordinary runs wait for one; a background run takes one only if another stays free
    (or, with a single slot, the service is idle), one background run at a time, and never waits."""

    def __init__(self, count: int):
        self.count, self.busy, self.background = max(1, count), 0, 0
        self.cond = threading.Condition()

    @contextmanager
    def take(self, background: bool = False) -> Iterator[None]:
        with self.cond:
            if background:
                keep_free = 1 if self.count > 1 else 0
                if self.background or self.count - self.busy - 1 < keep_free:
                    raise Busy("background")
            else:
                while self.busy >= self.count:
                    self.cond.wait()
            self.busy += 1
            self.background += background
        try:
            yield
        finally:
            with self.cond:
                self.busy -= 1
                self.background -= background
                self.cond.notify()


BACKGROUND_NICE = 10


class Refused(Exception):
    """A job this service will not run: ``status``/``code``/``detail`` go to the client."""

    def __init__(self, status: int, code: str, detail: str):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


LUALATEX_UNSANDBOXED = (
    "lualatex is disabled without the bwrap sandbox: LuaTeX's io.open reads absolute paths despite "
    "openin_any=p. Use pdflatex/xelatex, enable the sandbox, or set COMPILER_ALLOW_LUALATEX_UNSANDBOXED=1 "
    "(single-tenant development only)."
)


class Service:
    def __init__(self, cfg: Config, sandbox: Sandbox):
        self.cfg = cfg
        self.sandbox = sandbox
        self.registry = Registry(cfg.work_root, cfg.max_warm)
        self.slots = Slots(cfg.max_parallel)

    def engines(self) -> list[str]:
        if self.sandbox.mode == "none" and not self.cfg.allow_lualatex_unsandboxed:
            return sorted(e for e in jobs.ENGINE_FLAGS if e != "lualatex")
        return sorted(jobs.ENGINE_FLAGS)

    def health(self) -> tuple[int, dict]:
        mode = self.sandbox.mode if self.sandbox.available else UNAVAILABLE
        info = {"ok": self.sandbox.available, "sandbox": mode, "engines": self.engines(),
                "version": __version__, **self.sandbox.health_info()}
        if not self.sandbox.available:
            return 503, {**info, "detail": self.sandbox.reason}
        if self.sandbox.mode == "none":
            info["warning"] = NO_SANDBOX_WARNING
        return 200, info

    def check_request(self, action: str, request: dict, manifest: dict[str, str]) -> tuple[str, str]:
        """(engine, main) of an acceptable request, else SyncError/Refused."""
        if not self.sandbox.available:
            raise Refused(503, "sandbox_unavailable", self.sandbox.reason)
        main = safe_main(str(request.get("main") or ""))
        if main not in manifest:
            raise SyncError(f"main file {main!r} is not in the manifest")
        engine = str(request.get("engine") or "pdflatex")
        if engine not in jobs.ENGINE_FLAGS:
            raise SyncError(f"unknown engine {engine!r}")
        if action == "compile" and engine not in self.engines():
            raise Refused(422, "engine_disabled", LUALATEX_UNSANDBOXED)
        return engine, main

    def limits(self, timeout: object, background: bool = False) -> Limits:
        try:
            wanted = int(timeout) if timeout is not None else self.cfg.max_timeout
        except (TypeError, ValueError):
            wanted = self.cfg.max_timeout
        t = max(5, min(wanted, self.cfg.max_timeout))
        return Limits(timeout=t, mem_mb=self.cfg.mem_mb, cpu_seconds=min(self.cfg.cpu_seconds, t + 5),
                      fsize_mb=self.cfg.fsize_mb, nproc=self.cfg.nproc,
                      nice=BACKGROUND_NICE if background else 0)

    def run(self, pid: str, action: str, body: bytes) -> tuple[int, str, bytes]:
        request, files = read_request_tar(body)
        manifest = parse_manifest(request.get("manifest"))
        engine, main = self.check_request(action, request, manifest)
        background = action == "compile" and request.get("background") is True
        limits = self.limits(request.get("timeout"), background)
        project = Project(self.cfg.work_root, pid)
        lock = self.registry.lock(pid)
        if not lock.acquire(timeout=0 if background else self.cfg.max_timeout + 30):
            raise Busy(pid)
        try:
            self.registry.touch(pid)
            missing = project.sync(manifest, files)
            if missing:
                return _json(409, {"code": "missing", "detail": "files missing", "missing": missing})
            with self.slots.take(background):
                return self._job(project, action, engine, main, limits)
        finally:
            lock.release()
            self.registry.evict()

    def _job(self, project: Project, action: str, engine: str, main: str,
             limits: Limits) -> tuple[int, str, bytes]:
        max_log = self.cfg.max_log_kb * 1024
        if action == "wordcount":
            return _json(200, jobs.wordcount(self.sandbox, project.work, main, limits, max_log))
        result, outputs = jobs.compile_project(self.sandbox, project.work, engine, main, limits, max_log)
        log.info("compile %s: %s in %d ms", project.pid, result["status"], result["duration_ms"])
        return 200, "application/x-tar", jobs.result_tar(result, outputs)


def _json(status: int, payload: dict) -> tuple[int, str, bytes]:
    return status, "application/json", json.dumps(payload).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    service: Service
    protocol_version = "HTTP/1.1"
    server_version = f"sqa-compiler/{__version__}"

    def log_message(self, fmt: str, *args) -> None:
        log.debug("%s %s", self.address_string(), fmt % args)

    def _send(self, status: int, ctype: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _route(self) -> tuple[str, str | None] | None:
        m = _PATH_RE.match(self.path.split("?", 1)[0])
        if not m or not valid_project_id(m.group(1)):
            self._send(*_json(404, {"code": "not_found", "detail": "no such route"}))
            return None
        return m.group(1), m.group(2)

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        if self.path.split("?", 1)[0] == "/health":
            self._send(*_json(*self.service.health()))
            return
        route = self._route()
        if route and route[1] == "manifest":
            files = Project(self.service.cfg.work_root, route[0]).current_manifest()
            self._send(*_json(200, {"files": files}))
        elif route:
            self._send(*_json(405, {"code": "method", "detail": "use POST"}))

    def do_DELETE(self) -> None:  # noqa: N802
        route = self._route()
        if route and route[1] is None:
            self.service.registry.drop(route[0])
            self._send(*_json(200, {"ok": True}))
        elif route:
            self._send(*_json(405, {"code": "method", "detail": "use DELETE /projects/<id>"}))

    def do_POST(self) -> None:  # noqa: N802
        route = self._route()
        if not route:
            return
        if route[1] not in ("compile", "wordcount"):
            self._send(*_json(405, {"code": "method", "detail": "POST compile or wordcount"}))
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > self.service.cfg.max_body_mb * 1024 * 1024:
            self.close_connection = True
            self._send(*_json(413, {"code": "too_large", "detail": "missing or oversized body"}))
            return
        body = self.rfile.read(length)
        try:
            self._send(*self.service.run(route[0], route[1], body))
        except SyncError as exc:
            self._send(*_json(400, {"code": "bad_request", "detail": str(exc)}))
        except Refused as exc:
            self._send(*_json(exc.status, {"code": exc.code, "detail": exc.detail}))
        except Busy:
            self._send(*_json(429, {"code": "busy", "detail": "project is still compiling"}))
        except Exception as exc:  # noqa: BLE001 - report instead of dropping the connection
            log.exception("job failed")
            self._send(*_json(500, {"code": "error", "detail": f"{type(exc).__name__}: {exc}"}))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load()
    cfg.work_root.mkdir(parents=True, exist_ok=True)
    sandbox = probe(cfg.sandbox, cfg.work_root / ".probe", cfg)
    sandbox.start()
    Handler.service = Service(cfg, sandbox)
    server = ThreadingHTTPServer((cfg.host, cfg.port), Handler)
    server.daemon_threads = True
    log.info("sqa-compiler %s on %s:%d (sandbox %s, work %s)", __version__, cfg.host, cfg.port,
             sandbox.mode, cfg.work_root)
    if not sandbox.available:
        log.error("NOT READY: every compile is refused until the sandbox works. %s", sandbox.reason)
    elif sandbox.mode == "none":
        log.warning("!!! %s Engines: %s", NO_SANDBOX_WARNING, ", ".join(Handler.service.engines()))
    server.serve_forever()
