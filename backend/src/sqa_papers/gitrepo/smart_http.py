"""Smart HTTP: ``git http-backend`` as a CGI subprocess, request body streamed to its stdin.

- ``info/refs?service=git-upload-pack`` snapshots the project first, so clones and fetches
  see the live state.
- ``git-receive-pack`` (editors only): the body is first received in full (``incoming``: size cap,
  no compression, per-repository quota) without a lock or a database connection; only then does
  ``receive-pack`` run, from that file, while holding the project's git lock; when main moved, the
  push is applied to the live documents before the response is sent (on failure a
  ``git_apply_push`` job retries). The first push into an untouched project may bring any history,
  and owners may force-push (:mod:`.rewrite`).
- ``git-upload-pack`` request bodies are capped at ``UPLOAD_BUFFER_BYTES`` (``http-backend``
  buffers them whole in memory).
- Only the smart endpoints are served (no dumb-protocol file access).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from .. import db, jobs
from . import git, incoming, lock, pushers, rewrite
from . import repo as repo_mod
from .access import GitAccess, audit
from .apply import apply_push
from .snapshot import snapshot

log = logging.getLogger(__name__)

UPLOAD, RECEIVE = "git-upload-pack", "git-receive-pack"
CHUNK = 64 * 1024
UPLOAD_BUFFER_BYTES = 10 * 1024 * 1024  # fetch negotiation; git's own default buffer


def classify(method: str, git_path: str, service: str | None) -> str | None:
    """Which service a request belongs to, or None for anything we do not serve."""
    if method == "GET" and git_path == "info/refs" and service in (UPLOAD, RECEIVE):
        return service
    if method == "POST" and git_path in (UPLOAD, RECEIVE):
        return git_path
    return None


def _config(access: GitAccess, service: str, hide_main: bool) -> dict[str, str]:
    """The repository config of this request, as ``GIT_CONFIG_*``."""
    pairs = []
    if service == UPLOAD and not access.can_rewrite:  # replaced histories are their owners' to fetch
        pairs = [("uploadpack.hideRefs", "refs/backup")]
    elif service == RECEIVE and access.can_push:
        pairs = [("http.receivepack", "true"), ("receive.maxInputSize", str(incoming.push_max_bytes())),
                 ("receive.hideRefs", "refs/backup")]
        if hide_main:
            pairs.append(("receive.hideRefs", "refs/heads/main"))
        if access.can_rewrite:
            pairs.append(("receive.denyNonFastForwards", "false"))
    env = {"GIT_CONFIG_COUNT": str(len(pairs))} if pairs else {}
    for i, (key, value) in enumerate(pairs):
        env.update({f"GIT_CONFIG_KEY_{i}": key, f"GIT_CONFIG_VALUE_{i}": value})
    if service == RECEIVE and access.can_rewrite:
        env[repo_mod.MAY_REWRITE] = "1"
    return env


def cgi_env(request: Request, access: GitAccess, git_path: str, service: str,
            hide_main: bool = False) -> dict[str, str]:
    env = {
        "GIT_PROJECT_ROOT": str(repo_mod.root()),
        "GIT_HTTP_EXPORT_ALL": "1",
        "PATH_INFO": f"/{access.project_id}.git/{git_path}",
        "REQUEST_METHOD": request.method,
        "QUERY_STRING": request.url.query,
        "CONTENT_TYPE": request.headers.get("content-type", ""),
        "REMOTE_USER": access.remote_user,
        "REMOTE_ADDR": request.client.host if request.client else "",
        "GIT_HTTP_MAX_REQUEST_BUFFER": str(UPLOAD_BUFFER_BYTES),
    }
    optional = {"CONTENT_LENGTH": "content-length", "GIT_PROTOCOL": "git-protocol"}
    if service == UPLOAD:  # receive-pack bodies are never inflated (incoming.check_headers)
        optional["HTTP_CONTENT_ENCODING"] = "content-encoding"
    env.update({k: request.headers[h] for k, h in optional.items() if h in request.headers})
    return git.base_env({**env, **_config(access, service, hide_main)})


async def _feed(request: Request, proc: asyncio.subprocess.Process) -> None:
    fed = 0
    try:
        async for chunk in request.stream():
            fed += len(chunk)
            if fed > UPLOAD_BUFFER_BYTES:  # only upload-pack is fed from the request
                break
            if chunk:
                proc.stdin.write(chunk)
                await proc.stdin.drain()
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        with contextlib.suppress(Exception):
            proc.stdin.close()


async def _read_headers(stdout: asyncio.StreamReader) -> tuple[int, dict[str, str], bytes]:
    buf = b""
    while b"\r\n\r\n" not in buf and b"\n\n" not in buf:
        chunk = await stdout.read(CHUNK)
        if not chunk:
            break
        buf += chunk
    sep = b"\r\n\r\n" if b"\r\n\r\n" in buf else b"\n\n"
    head, _, rest = buf.partition(sep)
    status, headers = 200, {}
    for line in head.decode("latin-1").splitlines():
        key, _, value = line.partition(":")
        if key.strip().lower() == "status":
            status = int(value.strip().split()[0])
        elif key.strip():
            headers[key.strip()] = value.strip()
    return status, headers, rest


async def _nothing() -> None:
    return None


async def start_backend(request: Request, env: dict[str, str], body: Path | None = None):
    """Run ``git http-backend`` with the request (or the spooled ``body`` file) as its input;
    returns (process, status, headers, first body bytes, feeder)."""
    with contextlib.ExitStack() as files:
        stdin = files.enter_context(body.open("rb")) if body else asyncio.subprocess.PIPE
        proc = await asyncio.create_subprocess_exec(
            "git", "http-backend", env=env, stdin=stdin,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    feeder = asyncio.create_task(_nothing() if body else _feed(request, proc))
    stderr = asyncio.create_task(proc.stderr.read())
    status, headers, first = await _read_headers(proc.stdout)
    return proc, status, headers, first, (feeder, stderr)


async def _finish(proc, tasks) -> bytes:
    with contextlib.suppress(asyncio.CancelledError):
        await tasks[0]
    err = await tasks[1]
    await proc.wait()
    return err


async def _stream(proc, first: bytes, tasks) -> AsyncIterator[bytes]:
    done = False
    try:
        if first:
            yield first
        while chunk := await proc.stdout.read(CHUNK):
            yield chunk
        done = True
    finally:
        if not done:  # client went away: stop the backend instead of waiting on a full pipe
            tasks[0].cancel()
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
        err = await _finish(proc, tasks)
        if proc.returncode:
            log.warning("git http-backend exited %s: %s", proc.returncode, err[:300])


def _snapshot_now(project_id: str, only_if_new: bool = False) -> None:
    """Snapshot before serving; a failure is logged and the last committed state is served."""
    try:
        with db.connection() as conn:
            if only_if_new:
                row = conn.execute("SELECT git_head FROM projects WHERE id = %s", (project_id,)).fetchone()
                if row is None or row["git_head"] is not None:
                    return
            snapshot(conn, project_id)
    except Exception:  # noqa: BLE001 - serving the previous snapshot beats failing the clone
        log.exception("snapshot before git request failed for project %s", project_id)


async def serve_upload(request: Request, access: GitAccess, git_path: str) -> Response:
    if request.method == "GET":
        await run_in_threadpool(_snapshot_now, access.project_id)
    else:
        await run_in_threadpool(audit, access, UPLOAD, "ok")
    env = cgi_env(request, access, git_path, UPLOAD)
    proc, status, headers, first, tasks = await start_backend(request, env)
    return StreamingResponse(_stream(proc, first, tasks), status_code=status, headers=headers)


def after_push(conn, access: GitAccess, new: str) -> dict:
    """Apply main's move to the live project; on failure queue a retry job."""
    base = conn.execute("SELECT git_head FROM projects WHERE id = %s", (access.project_id,)).fetchone()
    old = (base or {}).get("git_head") or git.ZERO
    pushers.record(conn, access, old, new)  # the authenticated pusher of old..new (ADR 3 §9)
    conn.commit()
    try:
        return apply_push(conn, access.project_id, old, new, access.user_id)
    except Exception as exc:  # noqa: BLE001 - the push itself succeeded; the job retries the merge
        log.exception("applying push %s to project %s failed; queued a retry", new[:12], access.project_id)
        conn.rollback()
        jobs.enqueue("git_apply_push", {"project_id": access.project_id, "old": old, "new": new,
                                        "user_id": access.user_id}, conn=conn)
        conn.commit()
        return {"error": str(exc)[:300], "queued": True}


def _greet_push(project_id: str) -> bool:
    """Before a push is announced: the first snapshot; whether ``main`` is hidden (:mod:`.rewrite`)."""
    _snapshot_now(project_id, only_if_new=True)
    with db.connection() as conn:
        return rewrite.untouched(conn, project_id)


async def serve_receive(request: Request, access: GitAccess, git_path: str) -> Response:
    if not access.can_push:
        raise HTTPException(403, detail={"detail": "this access is read-only", "code": "forbidden"})
    if request.method == "GET":
        hide_main = await run_in_threadpool(_greet_push, access.project_id)
        proc, status, headers, first, tasks = await start_backend(
            request, cgi_env(request, access, git_path, RECEIVE, hide_main))
        return StreamingResponse(_stream(proc, first, tasks), status_code=status, headers=headers)
    try:
        async with incoming.spooled(request, access.project_id) as (body, size):
            return await _receive_received(request, access, git_path, body, size)
    except HTTPException as exc:
        if exc.status_code in (413, 415, 429):
            code = exc.detail.get("code") if isinstance(exc.detail, dict) else None
            await run_in_threadpool(audit, access, RECEIVE, "refused", {"reason": code})
        raise


async def _receive_received(request: Request, access: GitAccess, git_path: str, body: Path,
                            size: int) -> Response:
    """The body is on disk: only now take the project's lock (and its pooled connection)."""
    with contextlib.ExitStack() as stack:
        conn = await run_in_threadpool(stack.enter_context, lock.held(access.project_id))
        try:
            return await _receive_locked(request, access, git_path, conn, body, size)
        finally:
            await run_in_threadpool(stack.close)


def _received(conn, repo: Path, access: GitAccess, before: str | None, aside: str | None,
              held: str | None) -> dict:
    """What a finished ``receive-pack`` did to ``main``, applied to the live project → the audit detail."""
    if aside:
        rewrite.put_back(repo, aside)
    after = repo_mod.main_head(repo)
    force = bool(held and after) and rewrite.replaced(repo, before, after)
    if held and not force:
        rewrite.release(repo, held)
    detail: dict = {"old": before, "new": after}
    if not after or after == before:
        return detail
    if force:
        rewrite.keep_replaced(conn, repo, access.project_id, held, before, after, access.remote_user)
        detail["backup"] = held
    detail["apply"] = after_push(conn, access, after)
    if aside:
        rewrite.drop_empty_folders(conn, access.project_id)
    return detail


async def _receive_locked(request: Request, access: GitAccess, git_path: str, conn, body: Path,
                          size: int) -> Response:
    repo = await run_in_threadpool(repo_mod.ensure, access.project_id)
    before = await run_in_threadpool(repo_mod.main_head, repo)
    aside = await run_in_threadpool(rewrite.set_aside, conn, repo, access.project_id, body)
    held = await run_in_threadpool(rewrite.hold, repo, before, body) if access.can_rewrite else None
    env = {**cgi_env(request, access, git_path, RECEIVE), "CONTENT_LENGTH": str(size)}
    proc, status, headers, first, tasks = await start_backend(request, env, body)
    out = first + await proc.stdout.read()
    err = await _finish(proc, tasks)
    if proc.returncode:
        log.warning("git receive-pack for %s exited %s: %s", access.project_id, proc.returncode, err[:300])
    detail = await run_in_threadpool(_received, conn, repo, access, before, aside, held)
    await run_in_threadpool(audit, access, RECEIVE, "ok" if status < 400 else "error", detail)
    return Response(out, status_code=status, headers=headers)


async def handle(request: Request, access: GitAccess, git_path: str) -> Response:
    service = classify(request.method, git_path, request.query_params.get("service"))
    if service is None:
        raise HTTPException(404, detail={"detail": "not a smart-HTTP git endpoint", "code": "not_found"})
    if service == UPLOAD:
        return await serve_upload(request, access, git_path)
    return await serve_receive(request, access, git_path)
