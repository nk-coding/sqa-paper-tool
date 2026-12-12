"""Zip in (upload, with limits and path checks) and out (download of the live sources)."""

from __future__ import annotations

import io
import zipfile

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


def unpack(data: bytes) -> list[tuple[str, bytes | None]]:
    """``(relative path, content)`` per entry, folders with content ``None``.

    Every path is validated with ``paths.normalise`` (no ``..``, absolute paths, backslashes);
    one bad name rejects the whole archive before anything is written.
    """
    zf = _open(data)
    infos = [i for i in zf.infolist() if _wanted(i)]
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
    """Zip of materialized files (``materialize.files``); folders become directory entries."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            if f["kind"] == "folder":
                zf.writestr(f["path"] + "/", b"")
            else:
                zf.writestr(f["path"], f["data"])
    return buf.getvalue()
