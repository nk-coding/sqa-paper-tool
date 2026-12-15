"""Origin check for cookie-authenticated writes and websockets (docs/develop/auth.md, "Origin check").

``SameSite=Lax`` keeps the session cookie off cross-site requests, but a page on a sibling host under
the same registrable domain is *same-site*: it could fire body-less POSTs or open a member's
document socket. So every unsafe request (anything but GET, HEAD, OPTIONS) and every websocket
handshake that carries the session cookie must come with an ``Origin`` equal to the origin of
``PUBLIC_BASE_URL``. Requests without the cookie (agent tokens, share-link guests, git clients,
sign-in) are not touched. Browsers send ``Origin`` on every such request; a missing one is refused.
"""

from __future__ import annotations

from http.cookies import CookieError, SimpleCookie
from urllib.parse import urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send

from .. import config

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_LOOPBACK = frozenset({"localhost", "127.0.0.1", "::1"})


def origin_of(url: str) -> str:
    parts = urlsplit(url.strip())
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}" if parts.scheme and parts.netloc else ""


def allowed_origins(s: config.Settings) -> frozenset[str]:
    """The public origin; in development and test also its loopback aliases (localhost ⇄ 127.0.0.1)."""
    own = origin_of(s.public_base_url)
    parts = urlsplit(own)
    if s.app_env == "production" or parts.hostname not in _LOOPBACK:
        return frozenset({own})
    port = f":{parts.port}" if parts.port else ""
    return frozenset({own} | {f"{parts.scheme}://{h}{port}" for h in ("localhost", "127.0.0.1", "[::1]")})


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", ()):
        if key == name:
            return value.decode("latin-1")
    return None


def _has_session_cookie(scope: Scope, cookie_name: str) -> bool:
    raw = _header(scope, b"cookie")
    if not raw:
        return False
    try:
        jar = SimpleCookie(raw)
    except CookieError:
        return cookie_name in raw  # unparsable: be strict rather than skip the check
    return cookie_name in jar


def needs_check(scope: Scope, cookie_name: str) -> bool:
    if scope["type"] == "websocket":
        return _has_session_cookie(scope, cookie_name)
    if scope["type"] == "http" and scope.get("method", "GET").upper() not in SAFE_METHODS:
        return _has_session_cookie(scope, cookie_name)
    return False


class OriginCheck:
    """Pure ASGI middleware (BaseHTTPMiddleware does not see websockets)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        s = config.settings
        if needs_check(scope, s.session_cookie):
            origin = origin_of(_header(scope, b"origin") or "")
            if origin not in allowed_origins(s):
                await _refuse(scope, receive, send)
                return
        await self.app(scope, receive, send)


async def _refuse(scope: Scope, receive: Receive, send: Send) -> None:
    if scope["type"] == "websocket":
        await receive()  # websocket.connect
        await send({"type": "websocket.close", "code": 1008, "reason": "origin not allowed"})
        return
    body = b'{"detail":"request origin does not match the app","code":"origin_mismatch"}'
    await send({"type": "http.response.start", "status": 403,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})
