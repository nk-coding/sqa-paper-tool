"""File access under a warm directory that never follows a symbolic link.

What a run leaves in the project directory and its home is untrusted: TeX and the programs latexmk
starts write there, and a symlink ``sqa-out/output.blg -> /var/lib/compiler/<other>/work/main.tex``
would be read back as this project's build log, a symlinked directory or temp file would make the
next sync write into another project. The service, outside the sandbox, therefore opens every path
component itself, starting from a directory it opened, each with ``O_NOFOLLOW``: a symlink anywhere
on the way is an error (``ELOOP``/``ENOTDIR``), so whatever it opens lies inside the directory it
started from. Files are read only when ``fstat`` of the opened descriptor says regular file (a FIFO
would block, a device is not ours); new files are written to an ``O_EXCL`` temp name and renamed,
which replaces a symlink instead of writing through it. After every run ``remove_specials`` deletes
symlinks and other non-regular files, so the next request starts from plain files and directories.
"""

from __future__ import annotations

import errno
import os
import secrets
import shutil
import stat
from collections.abc import Callable, Iterator
from pathlib import Path

_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
_NEW_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
TMP_PREFIX = ".sqa-tmp-"  # names starting with ".sqa" are never project paths (workspace.safe_path)


def _child_dir(fd: int, name: str, create: bool) -> int:
    try:
        return os.open(name, _DIR_FLAGS, dir_fd=fd)
    except FileNotFoundError:
        if not create:
            raise
    except OSError as exc:  # ELOOP: a symlink; ENOTDIR: a file
        if not create or exc.errno not in (errno.ELOOP, errno.ENOTDIR):
            raise
        os.unlink(name, dir_fd=fd)
    os.mkdir(name, dir_fd=fd)
    return os.open(name, _DIR_FLAGS, dir_fd=fd)


def open_dir(root: Path, rel: str = "", create: bool = False) -> int:
    """Descriptor of the directory ``root/rel``, every component opened without following a link.
    With ``create``, missing directories are made and a symlink or file in the way is replaced by
    a directory; otherwise OSError."""
    fd = os.open(root, _DIR_FLAGS)
    try:
        for part in (p for p in rel.split("/") if p):
            child = _child_dir(fd, part, create)
            os.close(fd)
            fd = child
    except BaseException:
        os.close(fd)
        raise
    return fd


def read_file(dir_fd: int, name: str, limit: int | None = None) -> tuple[bytes, os.stat_result] | None:
    """(content, stat) of the regular file ``name`` in ``dir_fd``, at most ``limit`` bytes; None if it
    is missing, a symlink or anything but a regular file."""
    try:
        fd = os.open(name, _READ_FLAGS, dir_fd=dir_fd)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as fh:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None
        return (fh.read() if limit is None else fh.read(limit)), st


def _lstat(name: str, dir_fd: int) -> os.stat_result | None:
    try:
        return os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        return None


def write_file(root: Path, rel: str, data: bytes) -> os.stat_result:
    """Write ``root/rel`` (stamped with this host's clock) without following a link on the way: a
    directory in its place is removed, a symlink in its place is replaced, never written through."""
    parent, _, name = rel.rpartition("/")
    dfd = open_dir(root, parent, create=True)
    try:
        st = _lstat(name, dfd)
        if st is not None and stat.S_ISDIR(st.st_mode):
            shutil.rmtree(name, dir_fd=dfd)
        tmp = TMP_PREFIX + secrets.token_hex(8)
        with os.fdopen(os.open(tmp, _NEW_FLAGS, 0o666, dir_fd=dfd), "wb") as fh:
            fh.write(data)
        try:
            os.replace(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
        except OSError:
            os.unlink(tmp, dir_fd=dfd)
            raise
        return os.stat(name, dir_fd=dfd, follow_symlinks=False)
    finally:
        os.close(dfd)


def remove_file(root: Path, rel: str) -> None:
    """Unlink ``root/rel`` unless it is a directory; nothing if a link on the way leaves ``root``."""
    parent, _, name = rel.rpartition("/")
    try:
        dfd = open_dir(root, parent)
    except OSError:
        return
    try:
        st = _lstat(name, dfd)
        if st is not None and not stat.S_ISDIR(st.st_mode):
            os.unlink(name, dir_fd=dfd)
    finally:
        os.close(dfd)


def _fwalk(root: Path, topdown: bool = True) -> Iterator[tuple[str, list[str], list[str], int]]:
    """os.fwalk, which lists a symlink to a directory among the directories but never descends into
    it (nor into a symlinked ``root``); nothing for a missing ``root``."""
    if root.is_symlink() or not root.is_dir():
        return iter(())
    return os.fwalk(root, topdown=topdown)


def prune(root: Path, drop: Callable[[str, os.stat_result], bool]) -> None:
    """Unlink every non-directory under ``root`` for which ``drop(relative path, lstat)`` is true;
    symlinks (also those to directories) are entries like any other, never followed."""
    for dirpath, dirnames, filenames, dirfd in _fwalk(root):
        rel_dir = os.path.relpath(dirpath, root)
        dropped = set()
        for name in [*dirnames, *filenames]:
            st = _lstat(name, dirfd)
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            if st is not None and not stat.S_ISDIR(st.st_mode) and drop(rel, st):
                os.unlink(name, dir_fd=dirfd)
                dropped.add(name)
        dirnames[:] = [d for d in dirnames if d not in dropped]


def remove_specials(root: Path) -> None:
    """Delete symlinks, FIFOs, sockets and devices under ``root``: a run may leave only plain files."""
    prune(root, lambda _rel, st: not stat.S_ISREG(st.st_mode))


def regular_files(root: Path, skip: str | None = None) -> dict[str, os.stat_result]:
    """{relative path: lstat} of the regular files under ``root``, without the top-level ``skip``."""
    found: dict[str, os.stat_result] = {}
    for dirpath, dirnames, filenames, dirfd in _fwalk(root):
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir == ".":
            dirnames[:] = [d for d in dirnames if d != skip]
        for name in filenames:
            st = _lstat(name, dirfd)
            if st is not None and stat.S_ISREG(st.st_mode):
                found[name if rel_dir == "." else f"{rel_dir}/{name}"] = st
    return found


def remove_empty_dirs(root: Path, keep: str) -> None:
    """rmdir every empty directory under ``root`` except the top-level ``keep`` and what is in it."""
    for dirpath, dirnames, _files, dirfd in _fwalk(root, topdown=False):
        rel_dir = os.path.relpath(dirpath, root)
        if rel_dir == keep or rel_dir.startswith(keep + "/"):
            continue
        for name in dirnames:
            if rel_dir == "." and name == keep:
                continue
            try:
                os.rmdir(name, dir_fd=dirfd)
            except OSError:
                pass
