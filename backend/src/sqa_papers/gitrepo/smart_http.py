"""Smart HTTP: ``git http-backend`` as a CGI subprocess, request body streamed to its stdin.

- ``info/refs?service=git-upload-pack`` snapshots the project first, so clones and fetches
  see the live state.
- ``git-receive-pack`` (editors only) runs while holding the project's git lock; when main
  moved, the push is applied to the live documents before the response is sent (on failure
  a ``git_apply_push`` job retries).
- Only the smart endpoints are served (no dumb-protocol file access).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from .. import db, jobs
from . import git, lock
from . import repo as repo_mod
from .access import GitAccess, audit
from .apply import apply_push
from .snapshot import snapshot

log = logging.getLogger(__name__)

UPLOAD, RECEIVE = "git-upload-pack", "git-receive-pack"
CHUNK = 64 * 1024


def classify(method: str, git_path: str, service: str | None) -> str | None:
    """Which service a request belongs to, or None for anything we do not serve."""
    if method == "GET" and git_path == "info/refs" and service in (UPLOAD, RECEIVE):
        return service
    if method == "POST" and git_path in (UPLOAD, RECEIVE):
        return git_path
    return None


def cgi_env(request: Request, access: GitAccess, git_path: str, service: str) -> dict[str, str]:
    env = {
        "GIT_PROJECT_ROOT": str(repo_mod.root()),
        "GIT_HTTP_EXPORT_ALL": "1",
        "PATH_INFO": f"/{access.project_id}.git/{git_path}",
        "REQUEST_METHOD": request.method,
        "QUERY_STRING": request.url.query,
        "CONTENT_TYPE": request.headers.get("content-type", ""),
        "REMOTE_USER": access.remote_user,
        "REMOTE_ADDR": request.client.host if request.client else "",
        "GIT_HTTP_MAX_REQUEST_BUFFER": str((repo_mod.MAX_TOTAL_MB + 10) * 1024 * 1024),
    }
    optional = {"CONTENT_LENGTH": "content-length", "GIT_PROTOCOL": "git-protocol",
                "HTTP_CONTENT_ENCODING": "content-encoding"}
    env.update({k: request.headers[h] for k, h in optional.items() if h in request.headers})
    if service == RECEIVE and access.can_push:
        env.update({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.receivepack",
                    "GIT_CONFIG_VALUE_0": "true"})
    return git.base_env(env)


async def _feed(request: Request, proc: asyncio.subprocess.Process) -> None:
    try:
        async for chunk in request.stream():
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


async def start_backend(request: Request, env: dict[str, str]):
    """Run ``git http-backend``; returns (process, status, headers, first body bytes, feeder)."""
    proc = await asyncio.create_subprocess_exec(
        "git", "http-backend", env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    feeder = asyncio.create_task(_feed(request, proc))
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
    try:
        return apply_push(conn, access.project_id, old, new, access.user_id)
    except Exception as exc:  # noqa: BLE001 - the push itself succeeded; the job retries the merge
        log.exception("applying push %s to project %s failed; queued a retry", new[:12], access.project_id)
        conn.rollback()
        jobs.enqueue("git_apply_push", {"project_id": access.project_id, "old": old, "new": new,
                                        "user_id": access.user_id}, conn=conn)
        conn.commit()
        return {"error": str(exc)[:300], "queued": True}


async def serve_receive(request: Request, access: GitAccess, git_path: str) -> Response:
    if not access.can_push:
        raise HTTPException(403, detail={"detail": "this access is read-only", "code": "forbidden"})
    if request.method == "GET":
        await run_in_threadpool(_snapshot_now, access.project_id, True)
        proc, status, headers, first, tasks = await start_backend(
            request, cgi_env(request, access, git_path, RECEIVE))
        return StreamingResponse(_stream(proc, first, tasks), status_code=status, headers=headers)
    with contextlib.ExitStack() as stack:
        conn = await run_in_threadpool(stack.enter_context, lock.held(access.project_id))
        try:
            return await _receive_locked(request, access, git_path, conn)
        finally:
            await run_in_threadpool(stack.close)


async def _receive_locked(request: Request, access: GitAccess, git_path: str, conn) -> Response:
    repo = await run_in_threadpool(repo_mod.ensure, access.project_id)
    before = await run_in_threadpool(repo_mod.main_head, repo)
    proc, status, headers, first, tasks = await start_backend(
        request, cgi_env(request, access, git_path, RECEIVE))
    body = first + await proc.stdout.read()
    err = await _finish(proc, tasks)
    if proc.returncode:
        log.warning("git receive-pack for %s exited %s: %s", access.project_id, proc.returncode, err[:300])
    after = await run_in_threadpool(repo_mod.main_head, repo)
    detail: dict = {"old": before, "new": after}
    if after and after != before:
        detail["apply"] = await run_in_threadpool(after_push, conn, access, after)
    await run_in_threadpool(audit, access, RECEIVE, "ok" if status < 400 else "error", detail)
    return Response(body, status_code=status, headers=headers)


async def handle(request: Request, access: GitAccess, git_path: str) -> Response:
    service = classify(request.method, git_path, request.query_params.get("service"))
    if service is None:
        raise HTTPException(404, detail={"detail": "not a smart-HTTP git endpoint", "code": "not_found"})
    if service == UPLOAD:
        return await serve_upload(request, access, git_path)
    return await serve_receive(request, access, git_path)
