"""The tar format between the service and its build pods (mode k8s), the same both ways.

A transfer tar holds one JSON member (``build.json`` towards the pod, ``result.json`` back) and the
files of the two trees a run sees: ``work/…`` (the project directory, mounted at /work) and
``home/…`` (the project's HOME/TEXMFVAR). Only regular files and directories travel; symlinks and
special files are skipped. Member names are checked on both sides: relative, no ``.``/``..``/empty
segments, no control characters.
"""

from __future__ import annotations

import io
import json
import os
import re
import tarfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

ROOTS = ("work", "home")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True)
class Member:
    name: str              # "work/…" or "home/…"
    data: bytes | None     # None: a directory
    mtime: float


def split(name: str) -> tuple[str, str]:
    """``work/sqa-out/output.pdf`` → ``("work", "sqa-out/output.pdf")``; ValueError if unsafe."""
    parts = name.split("/") if isinstance(name, str) else []
    if (len(parts) < 2 or parts[0] not in ROOTS or _CONTROL_RE.search(name) or len(name) > 4096
            or any(p in ("", ".", "..") for p in parts)):
        raise ValueError(f"invalid transfer member {name!r}")
    return parts[0], "/".join(parts[1:])


def tree(root_key: str, root: Path) -> Iterator[tuple[str, Path]]:
    """Directories and regular files under ``root`` as ``(root_key/rel, path)``, parents first."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in [*sorted(dirnames), *sorted(filenames)]:
            path = Path(dirpath, name)
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                continue
            yield f"{root_key}/{path.relative_to(root).as_posix()}", path


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size, info.mode = len(data), 0o644
    tar.addfile(info, io.BytesIO(data))


def pack(meta_name: str, meta: dict, files: Iterable[tuple[str, Path | bytes]]) -> bytes:
    """A transfer tar: ``meta`` as JSON, then each file (a Path keeps its mtime) or bytes."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
        _add_bytes(tar, meta_name, json.dumps(meta).encode("utf-8"))
        for name, source in files:
            if isinstance(source, bytes):
                _add_bytes(tar, name, source)
            else:
                _add_path(tar, name, source)
    return buf.getvalue()


def _anonymous(info: tarfile.TarInfo) -> tarfile.TarInfo:
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    return info


def _add_path(tar: tarfile.TarFile, name: str, source: Path) -> None:
    """A directory (lstat), or a regular file read through an O_NOFOLLOW descriptor (its mtime
    kept); a symlink or special file found there instead is left out."""
    info = tar.gettarinfo(str(source), arcname=name)
    if info.isdir():
        tar.addfile(_anonymous(info))
        return
    try:
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return
    with os.fdopen(fd, "rb") as fh:
        info = tar.gettarinfo(arcname=name, fileobj=fh)
        if info.isfile():
            tar.addfile(_anonymous(info), fh)


def read(body: bytes, meta_name: str) -> tuple[dict, list[Member]]:
    """The JSON member and the files/directories of a transfer tar; ValueError if malformed."""
    meta: object = None
    members: list[Member] = []
    try:
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:") as tar:
            for info in tar:
                if info.name == meta_name and info.isfile():
                    meta = json.loads(tar.extractfile(info).read().decode("utf-8"))
                elif info.isdir():
                    split(info.name)
                    members.append(Member(info.name, None, info.mtime))
                elif info.isfile():
                    split(info.name)
                    members.append(Member(info.name, tar.extractfile(info).read(), info.mtime))
    except (tarfile.TarError, UnicodeDecodeError, json.JSONDecodeError, EOFError) as exc:
        raise ValueError(f"bad transfer archive: {exc}") from exc
    if not isinstance(meta, dict):
        raise ValueError(f"transfer archive without {meta_name}")
    return meta, members
