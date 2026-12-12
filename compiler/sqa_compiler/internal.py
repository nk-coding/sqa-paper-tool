"""The internal HTTP API for build pods (mode k8s), on ``COMPILER_INTERNAL_PORT`` (8061).

No Service exposes this port; build pods reach it at the compiler pod's own IP. Every route needs a
bearer token (``Authorization: Bearer <token>``) that is good for one build and, except a pool pod's
claim token while it waits, for one use:

    GET  /internal/builds/<id>/input   input token  → 200 application/x-tar (build.json with the
                                                       output token, work/…, home/…); 403 otherwise
    POST /internal/builds/<id>/output  output token, body application/x-tar (result.json + the files
                                       the run created or changed) → 200; 400 unusable; 403; 413
    GET  /internal/pool/<pod>/claim    claim token  → 200 a build's payload (as /input) or, after at
                                       most 55 s, 204: poll again; 403 once a build was handed out
"""

from __future__ import annotations

import json
import logging
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __version__
from .broker import Broker
from .pool import Pool

log = logging.getLogger("sqa_compiler.internal")
_ROUTE_RE = re.compile(r"^/internal/(builds|pool)/([a-z0-9-]{1,80})/(input|output|claim)$")
TAR = "application/x-tar"


class InternalHandler(BaseHTTPRequestHandler):
    broker: Broker
    pool: Pool
    max_body: int
    protocol_version = "HTTP/1.1"
    server_version = f"sqa-compiler-internal/{__version__}"

    def log_message(self, fmt: str, *args) -> None:
        log.debug("%s %s", self.address_string(), fmt % args)

    def _send(self, status: int, body: bytes = b"", ctype: str = "application/json") -> None:
        self.send_response(status)
        if status != 204:
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _error(self, status: int, code: str) -> None:
        self._send(status, json.dumps({"code": code}).encode("utf-8"))

    def _token(self) -> str | None:
        scheme, _, token = (self.headers.get("Authorization") or "").partition(" ")
        return token.strip() if scheme.lower() == "bearer" else None

    def _route(self, method: str) -> tuple[str, str, str] | None:
        m = _ROUTE_RE.match(self.path.split("?", 1)[0])
        allowed = {("builds", "input"): "GET", ("builds", "output"): "POST", ("pool", "claim"): "GET"}
        if not m or allowed.get((m.group(1), m.group(3))) != method:
            self._error(404, "not_found")
            return None
        return m.group(1), m.group(2), m.group(3)

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        route = self._route("GET")
        if route is None:
            return
        kind, ident, _ = route
        try:
            payload = (self.pool.claim(ident, self._token()) if kind == "pool"
                       else self.broker.take_input(ident, self._token()))
        except PermissionError:
            payload = None
        else:
            if payload is None and kind == "pool":
                self._send(204)
                return
        if payload is None:
            self._error(403, "forbidden")
        else:
            self._send(200, payload, TAR)

    def do_POST(self) -> None:  # noqa: N802
        route = self._route("POST")
        if route is None:
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > self.max_body:
            self.close_connection = True
            self._error(413, "too_large")
            return
        body = self.rfile.read(length)
        try:
            error = self.broker.put_output(route[1], self._token(), body)
        except PermissionError:
            self._error(403, "forbidden")
            return
        if error:
            self._error(400, "bad_output")
        else:
            self._send(200, b'{"ok": true}')


def serve(host: str, port: int, broker: Broker, pool: Pool, max_body: int) -> ThreadingHTTPServer:
    """Start the internal server in a daemon thread; ``server_address[1]`` is the bound port."""
    handler = type("BoundInternalHandler", (InternalHandler,),
                   {"broker": broker, "pool": pool, "max_body": max_body})
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, name="sqa-internal", daemon=True).start()
    return server
