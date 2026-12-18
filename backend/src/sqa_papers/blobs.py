"""Content-addressed storage of any bytes: ``<DATA_DIR>/blobs/<sha[:2]>/<sha>.pdf``.

Paper PDFs, build outputs and logs, binary project files and source versions (``sources``) share it;
identical bytes are stored once. The ``.pdf`` suffix is historical (the store began with PDFs) and
says nothing about the content type: callers keep that next to the hash (``mime`` columns).
"""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from collections.abc import Iterable, Iterator
from pathlib import Path

from .config import settings

_SHA_RE = re.compile(r"[0-9a-f]{64}")
_CHUNK = 256 * 1024


def blob_dir() -> Path:
    return settings.blob_dir


def path_for(sha256: str) -> Path:
    """Path of a stored blob (may not exist). Refuses anything that is not a hex digest."""
    if not _SHA_RE.fullmatch(sha256 or ""):
        raise ValueError(f"invalid blob id: {sha256!r}")
    return blob_dir() / sha256[:2] / f"{sha256}.pdf"


def put(data: bytes) -> str:
    """Store bytes atomically and return their sha256. Bytes already stored are not written again,
    but their file's mtime is refreshed: garbage collection (``housekeeping.collect_blobs``) spares
    blobs younger than its grace period, so a writer about to reference them is safe."""
    sha = hashlib.sha256(data).hexdigest()
    path = path_for(sha)
    if path.exists():
        try:
            os.utime(path)
            return sha
        except FileNotFoundError:  # collected just now: store it again
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{uuid.uuid4().hex[:12]}.tmp")  # unique per writer
    tmp.write_bytes(data)
    tmp.replace(path)
    return sha


def put_stream(chunks: Iterable[bytes], expected: str | None = None) -> str:
    """Store bytes that arrive in pieces (an archive entry) without holding them in memory; returns
    their sha256. ``expected``: the hash they must have (``ValueError`` otherwise, nothing stored)."""
    folder = blob_dir() / "tmp"
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f"{uuid.uuid4().hex}.tmp"
    digest = hashlib.sha256()
    try:
        with tmp.open("wb") as fh:
            for chunk in chunks:
                digest.update(chunk)
                fh.write(chunk)
        sha = digest.hexdigest()
        if expected is not None and sha != expected:
            raise ValueError(f"bytes do not match their name {expected}")
        path = path_for(sha)
        if path.exists():
            os.utime(path)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.replace(path)
        return sha
    finally:
        tmp.unlink(missing_ok=True)


def exists(sha256: str) -> bool:
    return path_for(sha256).exists()


def read(sha256: str) -> bytes:
    """The stored bytes (``FileNotFoundError`` when the blob is missing)."""
    return path_for(sha256).read_bytes()


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """Parse a single ``bytes=a-b`` range into inclusive (start, end); None = whole file.

    Raises ValueError for unsatisfiable ranges (caller answers 416).
    """
    if not header:
        return None
    m = re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", header)
    if not m or (m.group(1) == "" and m.group(2) == ""):
        return None
    if m.group(1) == "":
        length = int(m.group(2))
        if length == 0:
            raise ValueError("empty suffix range")
        start, end = max(size - length, 0), size - 1
    else:
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else size - 1
        end = min(end, size - 1)
    if start > end or start >= size:
        raise ValueError("unsatisfiable range")
    return start, end


def iter_range(path: Path, start: int, end: int) -> Iterator[bytes]:
    """Yield bytes ``start..end`` (inclusive) in chunks."""
    with path.open("rb") as fh:
        fh.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = fh.read(min(_CHUNK, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk
