"""FastAPI application factory.

Every module in ``sqa_papers.api.routes`` that exposes ``router`` is included under ``/api``.
If ``sqa_papers.mcp_server.build_mcp()`` exists, its ASGI app is mounted at ``/mcp`` and its
lifespan runs inside ours.
"""

from __future__ import annotations

import importlib
import logging
import pkgutil
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.gzip import DEFAULT_EXCLUDED_CONTENT_TYPES, GZipMiddleware

from .. import __version__, config, db, logscrub
from ..auth import users
from . import errors, routes
from .origin import OriginCheck

log = logging.getLogger(__name__)

# How long a request waits for a row or advisory lock before it is answered 503 ``busy`` (errors.py).
# Well below the pool's 30 s checkout wait: requests stuck behind one long transaction (a project being
# deleted) would otherwise keep all pooled connections and stall everyone else. The git lock, which
# waits for a push on purpose, has its own limit (gitrepo/lock.py).
LOCK_TIMEOUT = "10s"

Lifespan = Callable[[FastAPI], AbstractAsyncContextManager]


def api_routes(app: FastAPI) -> list:
    """Flattened HTTP routes (FastAPI ≥0.167 nests included routers); each has path, methods, dependant."""
    from fastapi.routing import iter_route_contexts

    return [c for c in iter_route_contexts(app.routes) if getattr(c, "dependant", None) is not None]


def route_modules() -> list[str]:
    return sorted(m.name for m in pkgutil.iter_modules(routes.__path__) if not m.name.startswith("_"))


def _include_routes(app: FastAPI) -> None:
    for name in route_modules():
        module = importlib.import_module(f"{routes.__name__}.{name}")
        router = getattr(module, "router", None)
        if router is not None:
            app.include_router(router, prefix="/api")
        root_router = getattr(module, "root_router", None)  # outside /api, e.g. /git smart HTTP
        if root_router is not None:
            app.include_router(root_router)


def _load_mcp() -> tuple[object, Lifespan | None] | None:
    try:
        module = importlib.import_module("sqa_papers.mcp_server")
    except ModuleNotFoundError as exc:
        if exc.name in ("sqa_papers.mcp_server",):
            return None
        raise
    build = getattr(module, "build_mcp", None)
    return build() if build else None


def check_settings() -> None:
    """Fail closed before serving (docs/develop/auth.md): insecure transport or incomplete OIDC."""
    s = config.settings
    problems = config.transport_problems(s) + config.secret_problems(s)
    if problems:
        raise RuntimeError("refusing to start: " + "; ".join(problems))
    if s.insecure_http_allowed:
        log.warning("APP_ENV=%s with ALLOW_INSECURE_HTTP: sign-in and session cookies travel over plain "
                    "HTTP; never use this for a shared install reachable from outside", s.app_env)
    if s.auth_mode == "oidc" and s.emergency_local_admin:
        log.warning("EMERGENCY_LOCAL_ADMIN is on: local admin accounts can sign in with a password")


def _startup() -> None:
    try:
        users.bootstrap_admin()
    except Exception as exc:  # noqa: BLE001 - the API still starts (health reports the DB)
        log.warning("startup without database: %s", exc)


# Responses that are not gzipped: Starlette's list (event streams, images, archives), PDFs (pdf.js turns
# off range requests for an encoded response), git packs (already compressed) and raw downloads.
GZIP_EXCLUDED = (*DEFAULT_EXCLUDED_CONTENT_TYPES, "application/pdf", "application/octet-stream",
                 "application/x-git-upload-pack-result", "application/x-git-receive-pack-result")


def create_app(with_mcp: bool = True) -> FastAPI:
    logscrub.install()  # uvicorn has configured its log handlers by now
    check_settings()
    mcp = _load_mcp() if with_mcp else None
    mcp_lifespan = mcp[1] if mcp else None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db.set_session(lock_timeout=LOCK_TIMEOUT)  # before the pool opens its connections
        _startup()
        if mcp_lifespan is not None:
            async with mcp_lifespan(app):
                yield
        else:
            yield
        db.close_pool()

    # The interactive API docs (Swagger UI from a CDN, in the app's origin) only in development.
    docs = config.settings.app_env == "development"
    app = FastAPI(title="SQA Paper Tool", version=__version__, lifespan=lifespan,
                  docs_url="/api/docs" if docs else None, openapi_url="/api/openapi.json" if docs else None,
                  redoc_url=None, strict_content_type=True)
    app.add_middleware(OriginCheck)
    # JSON compresses about 7:1 (the Verify queue: 164 KB → 23 KB). A deployment's ingress may compress
    # too; it leaves an encoded response alone. Without it (scripts/dev.sh, a forwarded port) the
    # browser waited for the raw bytes.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5,
                       exclude_content_types=GZIP_EXCLUDED)
    errors.install(app)
    _include_routes(app)
    if mcp is not None:
        app.mount("/mcp", mcp[0])
    return app
