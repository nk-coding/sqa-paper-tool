"""A push's request body, received in full before the push touches the repository or the database.

``spooled`` writes the body to ``DATA_DIR/git/.incoming/`` with a hard byte cap and only then hands
it to ``receive-pack``: a client that trickles its pack holds a file and a slot, never the project's
git lock or a pooled database connection (review H8). Refused here, before anything is written to
the repository:

- ``Content-Encoding`` other than identity (415): ``http-backend`` would inflate it without a cap,
  and git clients never compress receive-pack bodies (only upload-pack negotiation);
- a body over ``GIT_PUSH_MAX_MB`` (413), by ``Content-Length`` or while it streams in;
- a second push to the same project while one is being received (429; one slot per project, a
  non-blocking ``flock`` on ``.locks/<project_id>.push``);
- a push that would take the repository past ``GIT_REPO_MAX_MB`` on disk (413).
"""

from __future__ import annotations

import fcntl
import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from fastapi import HTTPException, Request

from ..config import settings
from . import repo as repo_mod

MB = 1024 * 1024


def push_max_bytes() -> int:
    return repo_mod.max_input_bytes()


def repo_max_bytes() -> int:
    return settings.git_repo_max_mb * MB


def _refuse(status: int, code: str, detail: str, headers: dict[str, str] | None = None) -> HTTPException:
    return HTTPException(status, detail={"detail": detail, "code": code}, headers=headers)


def check_headers(request: Request) -> None:
    """Refuse compressed or oversized pushes from their headers alone."""
    encoding = request.headers.get("content-encoding", "").strip().lower()
    if encoding not in ("", "identity"):
        raise _refuse(415, "unsupported_encoding", "compressed push bodies are not accepted")
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > push_max_bytes():
        raise _refuse(413, "too_large", f"push larger than {settings.git_push_max_mb} MB")


def disk_usage(path: Path) -> int:
    """Bytes of all regular files below ``path`` (0 if it does not exist)."""
    total = 0
    for folder, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                continue
    return total


def check_quota(project_id, incoming: int) -> None:
    """413 when the repository plus the received pack would exceed ``GIT_REPO_MAX_MB``."""
    if disk_usage(repo_mod.path(project_id)) + incoming > repo_max_bytes():
        raise _refuse(413, "quota_exceeded",
                      f"the project's git repository would exceed {settings.git_repo_max_mb} MB")


@contextmanager
def _push_slot(project_id):
    """One push per project being received at a time; a second one is refused, not queued."""
    locks = repo_mod.root() / ".locks"
    locks.mkdir(parents=True, exist_ok=True)
    fd = os.open(locks / f"{uuid.UUID(str(project_id))}.push", os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise _refuse(429, "busy", "another push to this project is being received",
                          {"Retry-After": "5"}) from None
        yield
    finally:
        os.close(fd)


async def _receive(request: Request, target: Path) -> int:
    size, cap = 0, push_max_bytes()
    with target.open("wb") as fh:
        async for chunk in request.stream():
            size += len(chunk)
            if size > cap:
                raise _refuse(413, "too_large", f"push larger than {settings.git_push_max_mb} MB")
            fh.write(chunk)
    return size


@asynccontextmanager
async def spooled(request: Request, project_id) -> AsyncIterator[tuple[Path, int]]:
    """``(path, size)`` of the fully received body; the file is removed afterwards."""
    check_headers(request)
    with _push_slot(project_id):
        folder = repo_mod.root() / ".incoming"
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{uuid.UUID(str(project_id))}-{uuid.uuid4().hex}.body"
        try:
            size = await _receive(request, target)
            check_quota(project_id, size)
            yield target, size
        finally:
            target.unlink(missing_ok=True)
