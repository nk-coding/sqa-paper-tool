"""Zip in (upload, with limits and path checks) and out (download of the live sources).

The download is streamed (``stream``): binaries are read from the blob store in chunks and the zip
is written to a non-seekable sink (entries with data descriptors), so a large project never sits
in memory whole (review M7c).
"""

from __future__ import annotations

import io
import time
import zipfile
from collections.abc import Iterator

from . import paths
from .errors import Invalid, TooLarge

MAX_ENTRIES = 2000
MAX_TOTAL_BYTES = 200 * 1024 * 1024
MAX_ENTRY_BYTES = 50 * 1024 * 1024
_JUNK = ("__MACOSX/",)
_JUNK_NAMES = {".DS_Store", "Thumbs.db"}


def _open(data: bytes) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise Invalid("not a valid zip file") from exc


def _wanted(info: zipfile.ZipInfo) -> bool:
    name = info.filename
    return not name.startswith(_JUNK) and name.rstrip("/").rsplit("/", 1)[-1] not in _JUNK_NAMES


def _common_root(names: list[str]) -> str:
    """A single top folder shared by every entry (GitHub-style archives) is stripped."""
    tops = {n.split("/", 1)[0] for n in names}
    if len(tops) == 1 and all("/" in n for n in names):
        return tops.pop() + "/"
    return ""


def _check_sizes(infos: list[zipfile.ZipInfo]) -> None:
    if len(infos) > MAX_ENTRIES:
        raise TooLarge(f"zip has more than {MAX_ENTRIES} entries")
    if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
        raise TooLarge(f"zip unpacks to more than {MAX_TOTAL_BYTES // 2**20} MB")
    if any(i.file_size > MAX_ENTRY_BYTES for i in infos):
        raise TooLarge(f"a zip entry is larger than {MAX_ENTRY_BYTES // 2**20} MB")


def _read_limited(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
    """Read at most the declared size (+1 to detect lying headers)."""
    with zf.open(info) as fh:
        data = fh.read(MAX_ENTRY_BYTES + 1)
    if len(data) > MAX_ENTRY_BYTES or len(data) != info.file_size:
        raise TooLarge(f"zip entry {info.filename} does not match its declared size")
    return data


def _leave_out(infos: list[zipfile.ZipInfo], skipped: list[dict]) -> list[zipfile.ZipInfo]:
    """The entries without a git repository and without names no project file may have (``-x.tex`` reads
    as an option); those go to ``skipped`` as ``{path, reason}``, the repository once."""
    kept = []
    for info in infos:
        segments = info.filename.split("/")
        if ".git" in segments:
            if all(s["reason"] != "git" for s in skipped):
                skipped.append({"path": ".git", "reason": "git"})
        elif any(s.startswith("-") for s in segments):
            skipped.append({"path": info.filename, "reason": "name"})
        else:
            kept.append(info)
    return kept


def unpack(data: bytes, skipped: list[dict] | None = None) -> list[tuple[str, bytes | None]]:
    """``(relative path, content)`` per entry, folders with content ``None``.

    Every path is validated with ``paths.normalise`` (no ``..``, absolute paths, backslashes);
    one bad name rejects the whole archive before anything is written. With a ``skipped`` list the merely
    unusable ones (:func:`_leave_out`) are left out and named there instead.
    """
    zf = _open(data)
    infos = [i for i in zf.infolist() if _wanted(i)]
    if skipped is not None:
        infos = _leave_out(infos, skipped)
    if any(i.flag_bits & 1 for i in infos):
        raise Invalid("the zip is protected with a password")
    _check_sizes(infos)
    for info in infos:
        paths.normalise(info.filename)  # absolute, backslash or ``..`` names reject the archive
    root = _common_root([i.filename for i in infos])
    planned = []
    for info in infos:
        rel = info.filename[len(root):]
        if not rel.strip("/"):
            continue
        planned.append((paths.normalise(rel), info))
    out: list[tuple[str, bytes | None]] = []
    for rel, info in planned:
        out.append((rel, None if info.is_dir() else _read_limited(zf, info)))
    return out


def build(files: list[dict]) -> bytes:
    """Zip of materialized files (``materialize.files``) in memory; folders become directory entries."""
    return b"".join(stream(files))

_STREAM_CHUNK = 256 * 1024


class _Sink(io.RawIOBase):
    """Write-only, non-seekable buffer the zip writer fills and ``stream`` drains."""

    def __init__(self) -> None:
        self._chunks: list[bytes] = []

    def writable(self) -> bool:
        return True

    def write(self, b) -> int:
        self._chunks.append(bytes(b))
        return len(b)

    def take(self) -> bytes:
        out = b"".join(self._chunks)
        self._chunks.clear()
        return out


def _entry(path: str, size: int) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(path, date_time=time.localtime()[:6])
    info.compress_type = zipfile.ZIP_DEFLATED
    info.file_size = size  # lets the writer pick zip64 for large entries up front
    return info


def _chunks(f: dict) -> Iterator[bytes]:
    if f.get("data") is not None:
        yield f["data"]
        return
    with open(f["blob"], "rb") as fh:
        while chunk := fh.read(_STREAM_CHUNK):
            yield chunk


def stream(files: list[dict]) -> Iterator[bytes]:
    """The zip of ``build``, yielded piece by piece; binaries may come lazily as ``{"blob", "size"}``
    (``materialize.files(lazy_binaries=True)``)."""
    sink = _Sink()
    with zipfile.ZipFile(sink, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            if f["kind"] == "folder":
                zf.writestr(f["path"] + "/", b"")
                continue
            size = len(f["data"]) if f.get("data") is not None else f["size"]
            with zf.open(_entry(f["path"], size), "w") as out:
                for chunk in _chunks(f):
                    out.write(chunk)
                    if data := sink.take():
                        yield data
            if data := sink.take():
                yield data
    yield sink.take()
