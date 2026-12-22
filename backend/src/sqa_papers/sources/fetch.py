"""Fetching web links (ADR 2 §9 "Fetching links"): only the URL leaves the house.

Runs in the worker (job ``source_fetch``, :mod:`.web`), never in an API request, and only on an explicit
*Add link* or *Refetch* by a member or a token (never by the checker, the chat or a viewer).

=====================  ==========================================================================
What leaves            ``GET`` of the URL with a generic ``User-Agent``, ``Accept`` and ``Accept-Encoding``
                       (plus ``Host``); no cookies (none are kept between hops), no ``Referer``, no
                       ``Authorization``, no body.
URL                    ``http``/``https``, ports 80/443 (``SOURCES_FETCH_PORTS``), no userinfo, ≤ 2048 chars;
                       ``SOURCES_FETCH_ALLOW`` (if set: only matching hosts) and ``SOURCES_FETCH_DENY``.
Names                  single-label names, ``*.svc``, ``*.cluster.local`` (and ``localhost``, ``*.local``,
                       ``*.internal``) are refused before any lookup.
Addresses              the name is resolved once per hop and refused if *any* address is loopback,
                       private, link-local (cloud metadata), CGNAT, multicast, unspecified, reserved or
                       otherwise not global, also when embedded (IPv4-mapped/-compatible, 6to4,
                       NAT64, Teredo).
Pinning                the connection goes to the vetted IP (:class:`_Backend`), while the URL keeps the
                       name: ``Host``, TLS SNI and the certificate check use the name, so DNS rebinding
                       cannot redirect the socket. Without TLS the same holds for ``Host``.
Redirects              followed by hand, at most 5; every hop is vetted again.
Limits                 20 s in total (every socket read and write gets the time left), body ≤ 10 MB after
                       decompression (gzip/deflate decoded here with a bounded output), content types of
                       ADR 2 §1; a PDF is refused with "add it as a paper".
Proxy                  ``SOURCES_FETCH_PROXY`` (http/https egress proxy): names and addresses are vetted
                       here as above, then the proxy connects by name (it is the egress point and enforces
                       its own rules; pinning through a ``CONNECT`` tunnel would break SNI).
=====================  ==========================================================================

:class:`Policy` carries the switches; :func:`policy` builds it from the settings. Its ``resolver``,
``test_networks`` and ``test_ca`` fields are the **test seam**: tests resolve names to a local server
and let exactly that loopback network through; configuration never sets them.
"""

from __future__ import annotations

import fnmatch
import ipaddress
import socket
import ssl
import time
import zlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpcore
import httpx

from ..access.common import AccessError

USER_AGENT = "Mozilla/5.0 (compatible; link-snapshot/1.0)"
ACCEPT = ("text/html, application/xhtml+xml;q=0.9, text/markdown;q=0.8, text/plain;q=0.8, "
          "text/csv;q=0.8, application/json;q=0.8")
MAX_URL = 2048
MAX_BYTES = 10 * 1024 * 1024
MAX_REDIRECTS = 5
TOTAL_SECONDS = 20.0
REDIRECTS = (301, 302, 303, 307, 308)
FORMATS = {"text/html": "html", "application/xhtml+xml": "html", "text/plain": "text",
           "text/markdown": "markdown", "text/x-markdown": "markdown", "text/csv": "csv",
           "application/json": "json"}
# Code (ADR 2 §1: a fetched code file is cited by lines like a project code file): ``text/x-*`` types
# (Markdown aside), these, or ``text/plain`` at a URL whose file name is a code file (raw.githubusercontent).
CODE_TYPES = ("application/javascript", "application/x-javascript", "application/typescript",
              "application/x-sh", "application/x-shellscript", "application/x-python", "application/x-ruby",
              "application/x-perl", "application/x-tex", "application/x-latex", "application/yaml",
              "application/x-yaml", "application/toml", "application/sql")
_NOT_CODE = ("md", "markdown", "csv", "tsv", "json", "ipynb", "txt")
PDF_TYPES = ("application/pdf", "application/x-pdf")
BLOCKED_SUFFIXES = ("svc", "cluster.local", "localhost", "local", "internal")
_CGNAT = ipaddress.ip_network("100.64.0.0/10")
_SITE_LOCAL = ipaddress.ip_network("fec0::/10")
_NAT64 = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
_IPV4_COMPATIBLE = ipaddress.ip_network("::/96")

Address = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str, int, float], list[str]]


class FetchError(AccessError):
    """A refused or failed fetch; ``code``: ``refused`` (URL/SSRF rules), ``disabled``, ``unsupported``
    (content type), ``pdf``, ``too_large``, ``timeout``, ``http`` (status), ``failed`` (network)."""

    def __init__(self, detail: str, code: str = "refused", status: int = 422):
        super().__init__(detail, code, status)


def system_resolve(host: str, port: int, timeout: float) -> list[str]:
    """Every address ``host`` resolves to (``getaddrinfo`` in a thread, bounded by ``timeout``)."""
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        infos = pool.submit(socket.getaddrinfo, host, port, type=socket.SOCK_STREAM).result(timeout)
    except FutureTimeout as exc:
        raise FetchError(f"{host}: the name lookup timed out", "timeout") from exc
    except OSError as exc:
        raise FetchError(f"{host}: the name does not resolve", "failed") from exc
    finally:
        pool.shutdown(wait=False)
    return list(dict.fromkeys(str(info[4][0]).split("%", 1)[0] for info in infos))


@dataclass(frozen=True)
class Policy:
    enabled: bool = True
    ports: frozenset[int] = frozenset({80, 443})
    allow: tuple[str, ...] = ()
    deny: tuple[str, ...] = ()
    proxy: str = ""
    total_seconds: float = TOTAL_SECONDS
    max_bytes: int = MAX_BYTES
    max_redirects: int = MAX_REDIRECTS
    resolver: Resolver = system_resolve
    # Test seam only (never from configuration): networks vetting lets through, a CA for a local server.
    test_networks: tuple = field(default=())
    test_ca: ssl.SSLContext | None = None


def policy() -> Policy:
    """The policy the settings describe (``SOURCES_WEB_FETCH``, ``SOURCES_FETCH_*``)."""
    from ..config import settings

    return Policy(enabled=settings.sources_web_fetch, ports=frozenset(settings.sources_fetch_ports),
                  allow=settings.sources_fetch_allow, deny=settings.sources_fetch_deny,
                  proxy=settings.sources_fetch_proxy)


# ── vetting ─────────────────────────────────────────────────────────────────────────────────────

def _embedded(ip: ipaddress.IPv6Address) -> list[tuple[str, ipaddress.IPv4Address]]:
    found = []
    if ip.ipv4_mapped:
        found.append(("IPv4-mapped", ip.ipv4_mapped))
    if ip.sixtofour:
        found.append(("6to4", ip.sixtofour))
    if ip.teredo:
        found += [("Teredo", v4) for v4 in ip.teredo]
    if any(ip in net for net in _NAT64):
        found.append(("NAT64", ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)))
    elif ip in _IPV4_COMPATIBLE and int(ip) > 1:
        found.append(("IPv4-compatible", ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)))
    return found


def _plain_problem(ip: Address) -> str | None:
    checks = (("loopback", ip.is_loopback), ("link-local (cloud metadata)", ip.is_link_local),
              ("unspecified", ip.is_unspecified), ("multicast", ip.is_multicast),
              ("shared address space (CGNAT)", ip.version == 4 and ip in _CGNAT),
              ("site-local", ip.version == 6 and ip in _SITE_LOCAL),
              ("private", ip.is_private), ("reserved", ip.is_reserved),
              ("not globally routable", not ip.is_global))
    return next((name for name, hit in checks if hit), None)


def address_problem(ip: Address, test_networks: tuple = ()) -> str | None:
    """Why ``ip`` must not be connected to (None: it may). Embedded IPv4 forms are judged by the
    IPv4 address inside; IPv4-mapped, -compatible and NAT64 forms by that address alone."""
    if any(ip in net for net in test_networks):
        return None
    if ip.version == 6:
        inner = _embedded(ip)
        for form, v4 in inner:
            problem = _plain_problem(v4)
            if problem and not any(v4 in net for net in test_networks):
                return f"{problem} ({form} {v4})"
        if inner and inner[0][0] in ("IPv4-mapped", "IPv4-compatible", "NAT64"):
            return None
    return _plain_problem(ip)


def _host_matches(host: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(host, p.strip().lower()) for p in patterns if p.strip())


def _literal(host: str) -> Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


@dataclass(frozen=True)
class Target:
    """A vetted URL: its ``url`` (fragment dropped), ``host`` (ASCII), ``port``, and once resolved the
    ``ip`` the connection is pinned to."""

    url: httpx.URL
    host: str
    port: int
    ip: str = ""


def check_url(raw: str, pol: Policy) -> Target:
    """The static rules (no lookup): scheme, port, userinfo, length, names, allow/deny patterns."""
    text = str(raw or "").strip()
    if not text:
        raise FetchError("a URL is required")
    if len(text) > MAX_URL:
        raise FetchError(f"the URL is longer than {MAX_URL} characters")
    if any(ord(c) < 33 for c in text):
        raise FetchError("the URL contains spaces or control characters")
    try:
        url = httpx.URL(text)
        host = url.raw_host.decode("ascii").lower().rstrip(".")
    except (httpx.InvalidURL, UnicodeError, ValueError) as exc:
        raise FetchError(f"not a valid URL: {exc}") from exc
    if url.scheme not in ("http", "https"):
        raise FetchError("only http and https links can be fetched")
    if url.userinfo:
        raise FetchError("a URL with a user name or password is refused")
    port = url.port or (443 if url.scheme == "https" else 80)
    if port not in pol.ports:
        raise FetchError(f"port {port} is not allowed (allowed: {', '.join(map(str, sorted(pol.ports)))})")
    _check_host(host, pol)
    return Target(url.copy_with(fragment=None), host, port)


def _check_host(host: str, pol: Policy) -> None:
    if not host:
        raise FetchError("the URL has no host")
    ip = _literal(host)
    if ip is None and "." not in host:
        raise FetchError(f"{host!r} is a single-label name (internal hosts are refused)")
    if ip is None and any(host == s or host.endswith("." + s) for s in BLOCKED_SUFFIXES):
        raise FetchError(f"{host!r} is a cluster-internal name")
    if _host_matches(host, pol.deny):
        raise FetchError(f"{host!r} is on this server's deny list (SOURCES_FETCH_DENY)")
    if pol.allow and not _host_matches(host, pol.allow):
        raise FetchError(f"{host!r} is not on this server's allow list (SOURCES_FETCH_ALLOW)")
    if ip is not None and (problem := address_problem(ip, pol.test_networks)):
        raise FetchError(f"{host} is a {problem} address")


def vet(raw: str, pol: Policy, timeout: float) -> Target:
    """:func:`check_url`, then resolve the name and refuse if *any* of its addresses is internal; the
    returned target is pinned to the first address."""
    target = check_url(raw, pol)
    ip = _literal(target.host)
    addresses = [str(ip)] if ip is not None else pol.resolver(target.host, target.port, timeout)
    if not addresses:
        raise FetchError(f"{target.host}: the name does not resolve", "failed")
    for found in addresses:
        problem = address_problem(ipaddress.ip_address(found), pol.test_networks)
        if problem:
            raise FetchError(f"{target.host} resolves to a {problem} address ({found})")
    return Target(target.url, target.host, target.port, addresses[0])


# ── the pinned connection ──────────────────────────────────────────────────────────────────────

class _Deadline:
    def __init__(self, seconds: float) -> None:
        self.at = time.monotonic() + seconds
        self.seconds = seconds

    def left(self, timeout: float | None = None) -> float:
        left = self.at - time.monotonic()
        if left <= 0:
            raise FetchError(f"the fetch took longer than {self.seconds:g} s", "timeout")
        return left if timeout is None else min(timeout, left)


class _Stream(httpcore.NetworkStream):
    """A socket stream whose every read and write gets at most the time left of the whole fetch."""

    def __init__(self, inner: httpcore.NetworkStream, deadline: _Deadline) -> None:
        self._inner, self._deadline = inner, deadline

    def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        return self._inner.read(max_bytes, self._deadline.left(timeout))

    def write(self, buffer: bytes, timeout: float | None = None) -> None:
        self._inner.write(buffer, self._deadline.left(timeout))

    def close(self) -> None:
        self._inner.close()

    def start_tls(self, ssl_context, server_hostname=None, timeout=None) -> httpcore.NetworkStream:
        inner = self._inner.start_tls(ssl_context, server_hostname, self._deadline.left(timeout))
        return _Stream(inner, self._deadline)

    def get_extra_info(self, info: str):
        return self._inner.get_extra_info(info)


class _Backend(httpcore.SyncBackend):
    """Connects ``pin = (name, ip)`` to the vetted ``ip`` and refuses every other host (``pin`` None:
    the egress proxy). TLS keeps the name from the URL for SNI and the certificate check."""

    def __init__(self, deadline: _Deadline, pin: tuple[str, str] | None) -> None:
        self.deadline, self.pin = deadline, pin

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        if self.pin is not None:
            name, ip = self.pin
            if host.lower().rstrip(".") != name:
                raise httpcore.ConnectError(f"refusing to connect to {host!r}: not the vetted host")
            host = ip
        stream = super().connect_tcp(host, port, self.deadline.left(timeout), local_address, socket_options)
        return _Stream(stream, self.deadline)


class _Transport(httpx.HTTPTransport):
    """httpx's transport over our own httpcore pool (``handle_request`` and ``close`` use ``_pool``)."""

    def __init__(self, pool: httpcore.ConnectionPool) -> None:  # noqa: D107 - no super(): own pool
        self._pool = pool


def _transport(target: Target, pol: Policy, deadline: _Deadline) -> _Transport:
    ctx = pol.test_ca or httpx.create_ssl_context(trust_env=False)
    if not pol.proxy:
        backend = _Backend(deadline, (target.host, target.ip))
        return _Transport(httpcore.ConnectionPool(ssl_context=ctx, max_connections=1, retries=0,
                                                  network_backend=backend))
    proxy = httpx.Proxy(pol.proxy)
    if proxy.url.scheme not in ("http", "https"):
        raise FetchError("SOURCES_FETCH_PROXY must be an http:// or https:// proxy", "disabled", 409)
    return _Transport(httpcore.HTTPProxy(
        proxy_url=httpcore.URL(scheme=proxy.url.raw_scheme, host=proxy.url.raw_host, port=proxy.url.port,
                               target=proxy.url.raw_path),
        proxy_auth=proxy.raw_auth, ssl_context=ctx, max_connections=1, retries=0,
        network_backend=_Backend(deadline, None)))


# ── the fetch ──────────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Fetched:
    """What a fetch brings home: the body (decoded transfer encoding) and the facts for ``meta``."""

    url: str
    final_url: str
    status: int
    mime: str
    format: str
    charset: str | None
    etag: str | None
    last_modified: str | None
    redirects: tuple[str, ...]
    fetched_at: str
    body: bytes

    def meta(self) -> dict:
        return {"url": self.url, "final_url": self.final_url, "status": self.status,
                "content_type": self.mime, "charset": self.charset, "etag": self.etag,
                "last_modified": self.last_modified, "redirects": list(self.redirects),
                "fetched_at": self.fetched_at}


def request_for(target: Target) -> httpx.Request:
    """The one request that leaves: the URL and three generic headers (``Host`` comes from the URL)."""
    return httpx.Request("GET", target.url, headers=[("User-Agent", USER_AGENT), ("Accept", ACCEPT),
                                                     ("Accept-Encoding", "gzip, deflate")])


def fetch(url: str, pol: Policy) -> Fetched:
    """Fetch ``url`` under ``pol`` (see the module doc); :class:`FetchError` names what was refused."""
    if not pol.enabled:
        raise FetchError("fetching is disabled on this server", "disabled", 409)
    deadline = _Deadline(pol.total_seconds)
    hops: list[str] = []
    current = str(url)
    while True:
        target = vet(current, pol, deadline.left())
        status, headers, body = _exchange(target, pol, deadline)
        if status in REDIRECTS:
            location = headers.get("location")
            if not location:
                raise FetchError(f"the server answered {status} without a Location", "http")
            if len(hops) >= pol.max_redirects:
                raise FetchError(f"more than {pol.max_redirects} redirects", "refused")
            hops.append(str(target.url))
            current = str(target.url.join(location))
            continue
        return _result(str(url), target, status, headers, body, hops)


def _result(url: str, target: Target, status: int, headers: httpx.Headers, body: bytes | None,
            hops: list[str]) -> Fetched:
    if not 200 <= status < 300:
        raise FetchError(f"the server answered {status}", "http")
    mime, charset = _content_type(headers.get("content-type", ""))
    assert body is not None
    fmt = _format(mime, body, target.url.path)
    return Fetched(url, str(target.url), status, mime, fmt, charset, headers.get("etag"),
                   headers.get("last-modified"), tuple(hops), datetime.now(UTC).isoformat(), body)


def _content_type(value: str) -> tuple[str, str | None]:
    mime, _, params = value.partition(";")
    charset = None
    for param in params.split(";"):
        key, _, val = param.partition("=")
        if key.strip().lower() == "charset" and val.strip():
            charset = val.strip().strip("\"'").lower()
    return mime.strip().lower(), charset


def is_code_path(path: str) -> bool:
    """Whether a URL path names a code file (``…/eval.py``, ``Makefile``): a known code extension."""
    from .resolve import code

    base = path.rsplit("/", 1)[-1].lower()
    ext = base.rsplit(".", 1)[-1] if "." in base else ""
    if base in code.FILE_NAMES or ext == "log":
        return True
    return code.language(base) != "plaintext" and ext not in _NOT_CODE


def _format(mime: str, body: bytes, path: str) -> str:
    if mime in PDF_TYPES or body[:5] == b"%PDF-":
        raise FetchError("this link is a PDF: add it as a paper (Literature → Add paper)", "pdf")
    fmt = FORMATS.get(mime) or ("code" if mime in CODE_TYPES or mime.startswith("text/x-") else None)
    if fmt is None:
        raise FetchError(f"content type {mime or 'none'!r} is not supported (HTML, plain text, Markdown, "
                         "CSV, JSON or code)", "unsupported")
    ext = path.rsplit("/", 1)[-1].rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    if fmt == "text" and ext in ("md", "markdown", "csv", "json"):
        return {"md": "markdown", "markdown": "markdown"}.get(ext, ext)
    return "code" if fmt == "text" and is_code_path(path) else fmt


def _exchange(target: Target, pol: Policy, deadline: _Deadline) -> tuple[int, httpx.Headers, bytes | None]:
    """One request on a fresh pinned connection: status, headers and (unless a redirect) the body."""
    transport = _transport(target, pol, deadline)
    try:
        response = transport.handle_request(request_for(target))
        try:
            if response.status_code in REDIRECTS or not 200 <= response.status_code < 300:
                return response.status_code, response.headers, None
            return response.status_code, response.headers, _body(response, pol.max_bytes)
        finally:
            response.close()
    except FetchError:
        raise
    except httpx.TimeoutException as exc:
        raise FetchError(f"{target.host}: the server did not answer in time", "timeout") from exc
    except (httpx.HTTPError, httpcore.ConnectError, OSError) as exc:
        raise FetchError(f"{target.host}: {_reason(exc)}", "failed") from exc
    finally:
        transport.close()


def _reason(exc: Exception) -> str:
    text = str(exc) or type(exc).__name__
    if "CERTIFICATE_VERIFY_FAILED" in text or "certificate" in text.lower():
        return "the TLS certificate does not match the host or is not trusted"
    return text[:200]


def _decoder(encoding: str):
    coding = encoding.strip().lower()
    if coding in ("", "identity"):
        return None
    if coding in ("gzip", "x-gzip"):
        return zlib.decompressobj(16 + zlib.MAX_WBITS)
    if coding == "deflate":
        return zlib.decompressobj(32 + zlib.MAX_WBITS)
    raise FetchError(f"content encoding {coding!r} is not supported", "unsupported")


def _body(response: httpx.Response, limit: int) -> bytes:
    """The body, transfer coding decoded here with bounded output: at most ``limit`` bytes after
    decompression (a gzip bomb stops at the limit, it is never inflated whole)."""
    too_large = FetchError(f"the page is larger than {limit // (1024 * 1024)} MB", "too_large", 413)
    length = response.headers.get("content-length", "")
    if length.isdigit() and int(length) > limit:
        raise too_large
    decoder = _decoder(response.headers.get("content-encoding", ""))
    out = bytearray()
    for chunk in response.iter_raw():
        piece = chunk if decoder is None else decoder.decompress(chunk, limit + 1 - len(out))
        out += piece
        if len(out) > limit or (decoder is not None and decoder.unconsumed_tail):
            raise too_large
    if decoder is not None:
        try:
            out += decoder.flush()
        except zlib.error as exc:
            raise FetchError("the compressed body is corrupt", "failed") from exc
        if len(out) > limit:
            raise too_large
    return bytes(out)
