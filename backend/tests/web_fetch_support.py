"""A local web server for the link-fetch guards (ADR 2 §9): tests never touch the internet.

The server binds to 127.0.0.1 on a free port, serves canned answers per path and records every request
it receives (method, path, headers, body). :func:`policy` is the explicit test seam of
``sources.fetch``: names resolve through a dictionary (to the server, or to the addresses a test wants
refused), only ``127.0.0.1/32`` is let through the vetting, the server's port is allowed, and an
optional test CA verifies the server's certificate (issued for ``fetch.test`` only).
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import ssl
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from sqa_papers.sources import fetch

LOOPBACK = (ipaddress.ip_network("127.0.0.1/32"),)
CERT_NAME = "fetch.test"


@dataclass
class Answer:
    status: int = 200
    body: bytes = b""
    headers: dict = field(default_factory=lambda: {"Content-Type": "text/html; charset=utf-8"})
    before: Callable[[], None] | None = None  # e.g. a sleep


@dataclass
class Seen:
    method: str
    path: str
    headers: list[tuple[str, str]]
    body: bytes
    sni: str | None = None


class LocalServer:
    def __init__(self, tls_dir: Path | None = None) -> None:
        self.answers: dict[str, Answer] = {}
        self.seen: list[Seen] = []
        self.sni: list[str | None] = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # quiet
                pass

            def do_GET(self):  # noqa: N802
                server.handle(self)

            do_POST = do_PUT = do_HEAD = do_GET  # noqa: N815 - recorded, never expected

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.ca: ssl.SSLContext | None = None
        if tls_dir is not None:
            self._tls(tls_dir)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def _tls(self, tls_dir: Path) -> None:
        ca_pem, cert_pem, key_pem = make_certificates()
        (tls_dir / "cert.pem").write_bytes(cert_pem + ca_pem)
        (tls_dir / "key.pem").write_bytes(key_pem)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(tls_dir / "cert.pem", tls_dir / "key.pem")
        ctx.sni_callback = lambda sock, name, _ctx: self.sni.append(name)
        self.httpd.socket = ctx.wrap_socket(self.httpd.socket, server_side=True)
        self.ca = ssl.create_default_context(cadata=ca_pem.decode())

    def handle(self, req: BaseHTTPRequestHandler) -> None:
        length = int(req.headers.get("Content-Length") or 0)
        body = req.rfile.read(length) if length else b""
        self.seen.append(Seen(req.command, req.path, list(req.headers.items()), body))
        answer = self.answers.get(req.path.split("?", 1)[0], Answer(404, b"not here"))
        if answer.before:
            answer.before()
        try:
            req.send_response(answer.status)
            for name, value in answer.headers.items():
                req.send_header(name, value)
            if "Content-Length" not in answer.headers:
                req.send_header("Content-Length", str(len(answer.body)))
            req.end_headers()
            req.wfile.write(answer.body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def url(self, path: str = "/", host: str = CERT_NAME, scheme: str = "http") -> str:
        return f"{scheme}://{host}:{self.port}{path}"

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


class Names:
    """A fake resolver: name → addresses (a list, or a callable for answers that change per lookup)."""

    def __init__(self, table: dict) -> None:
        self.table = table
        self.calls: list[str] = []

    def __call__(self, host: str, port: int, timeout: float) -> list[str]:
        self.calls.append(host)
        found = self.table.get(host)
        if found is None:
            raise fetch.FetchError(f"{host}: the name does not resolve", "failed")
        return list(found() if callable(found) else found)


def policy(server: LocalServer | None = None, names: dict | None = None, **kw) -> fetch.Policy:
    """The test seam: names resolve through ``names`` (default: fetch.test → the server), the server's
    loopback address is let through, its port allowed, its certificate trusted."""
    table = {CERT_NAME: ["127.0.0.1"], **(names or {})}
    ports = frozenset({80, 443} | ({server.port} if server else set()))
    return fetch.Policy(ports=ports, resolver=kw.pop("resolver", Names(table)), test_networks=LOOPBACK,
                        test_ca=server.ca if server else None, **kw)


def strict(names: dict, **kw) -> fetch.Policy:
    """The real vetting (no network let through) with a fake resolver: what a refusal test exercises."""
    return fetch.Policy(resolver=Names(names), **kw)


def make_certificates() -> tuple[bytes, bytes, bytes]:
    """(CA certificate, leaf certificate for ``fetch.test``, leaf key) in PEM."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    now = dt.datetime.now(dt.UTC)
    ca_key, leaf_key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "fetch test CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name).public_key(ca_key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=1))
          .not_valid_after(now + dt.timedelta(days=2))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
          .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                       content_commitment=False, key_encipherment=False,
                                       data_encipherment=False, key_agreement=False, encipher_only=False,
                                       decipher_only=False), critical=True)
          .sign(ca_key, hashes.SHA256()))
    leaf = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, CERT_NAME)]))
            .issuer_name(ca_name).public_key(leaf_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=2))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(CERT_NAME)]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
                           critical=False)
            .sign(ca_key, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    key = leaf_key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return ca.public_bytes(pem), leaf.public_bytes(pem), key


def run_fetch(source_id: str) -> dict:
    """Run the latest ``source_fetch`` job of a source as the worker would."""
    from sqa_papers import db
    from sqa_papers.sources import web

    with db.connection() as conn:
        job = conn.execute("SELECT payload FROM jobs WHERE kind = 'source_fetch' "
                           "AND payload->>'source_id' = %s ORDER BY id DESC LIMIT 1",
                           (str(source_id),)).fetchone()
    assert job is not None, "no fetch was queued"
    return web.run(job["payload"])


def add_link(client, pid: str, url: str, *, fetch_now: bool = True) -> dict:
    """Add a link through the people's route and (by default) run its fetch; the source's detail."""
    made = client.post(f"/api/projects/{pid}/sources/links", json={"url": url})
    assert made.status_code == 201, made.text
    if fetch_now:
        done = run_fetch(made.json()["id"])
        assert done.get("state") == "done", done
    found = client.get(f"/api/projects/{pid}/sources/{made.json()['key']}")
    assert found.status_code == 200, found.text
    return found.json()
