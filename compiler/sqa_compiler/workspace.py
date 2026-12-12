"""Warm per-project directories: sync from a tar of changed files + a full manifest, LRU eviction.

Layout under ``work_root``::

    <project_id>/state.json   {path: [sha256, size, mtime_ns]} of the synced sources (not visible to TeX)
    <project_id>/work/         the project tree (mounted at /work in the sandbox)
    <project_id>/work/sqa-out/ latexmk -outdir (aux files stay warm between runs)

Every request carries the complete manifest ``{path: sha256}``. Files not in it are deleted;
files whose recorded hash differs (or that a run modified) are reported as missing so the caller
resends them. Paths are project-relative, ``/``-separated, without ``..`` or dot components,
control characters or segments starting with ``-`` (they would read as options to latexmk/texcount).
The main file is stricter still (``safe_main``): latexmk puts it into ``sh -c`` command lines.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import tarfile
import threading
import time
from pathlib import Path

OUTDIR = "sqa-out"
REQUEST_MEMBER = ".sqa-request.json"
_PID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
_SHA_RE = re.compile(r"[0-9a-f]{64}")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
# Main-file segments: word characters, dot, plus, hyphen, inner spaces; first character a word
# character. Nothing a shell treats specially inside double quotes, no option-like leading "-".
_MAIN_SEGMENT_RE = re.compile(r"\w(?:[\w.+ -]*[\w.+-])?")


class SyncError(ValueError):
    """Bad request content (path, hash, tar)."""


def valid_project_id(pid: str) -> bool:
    return bool(_PID_RE.fullmatch(pid or ""))


def safe_path(path: str) -> str:
    """Normalised project-relative path or SyncError."""
    if (not isinstance(path, str) or not path or len(path) > 1024 or _CONTROL_RE.search(path)
            or "\\" in path or path.startswith("/")):
        raise SyncError(f"invalid path: {path!r}")
    parts = path.split("/")
    if any(p in ("", ".", "..") or p.startswith((".sqa", "-")) for p in parts):
        raise SyncError(f"invalid path: {path!r}")
    if parts[0] == OUTDIR:
        raise SyncError(f"{OUTDIR}/ is reserved for build output: {path!r}")
    return "/".join(parts)


def safe_main(path: str) -> str:
    """``safe_path`` plus a conservative character set for the file handed to latexmk/texcount."""
    path = safe_path(path)
    if not all(_MAIN_SEGMENT_RE.fullmatch(p) for p in path.split("/")):
        raise SyncError(f"invalid main file name {path!r}: use letters, digits, '_', '.', '+', '-' "
                        "and inner spaces only")
    return path


def parse_manifest(raw: object) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise SyncError("manifest must be an object {path: sha256}")
    out: dict[str, str] = {}
    for path, sha in raw.items():
        if not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
            raise SyncError(f"invalid sha256 for {path!r}")
        out[safe_path(path)] = sha
    return out


def read_request_tar(body: bytes) -> tuple[dict, dict[str, bytes]]:
    """Split a request tar into its JSON request and ``{path: bytes}`` of the files it carries."""
    request: dict | None = None
    files: dict[str, bytes] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(body), mode="r:*") as tar:
            for member in tar:
                if not member.isfile():
                    continue
                data = tar.extractfile(member).read()
                if member.name == REQUEST_MEMBER:
                    request = json.loads(data.decode("utf-8"))
                else:
                    files[safe_path(member.name)] = data
    except (tarfile.TarError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SyncError(f"bad request archive: {exc}") from exc
    if not isinstance(request, dict):
        raise SyncError(f"request archive needs {REQUEST_MEMBER}")
    return request, files


class Project:
    def __init__(self, root: Path, pid: str):
        self.pid = pid
        self.base = root / pid
        self.work = self.base / "work"
        self.state_file = self.base / "state.json"

    def load_state(self) -> dict[str, list]:
        try:
            return json.loads(self.state_file.read_text("utf-8"))
        except (OSError, ValueError):
            return {}

    def save_state(self, state: dict[str, list]) -> None:
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(state), "utf-8")
        tmp.replace(self.state_file)

    def current_manifest(self) -> dict[str, str]:
        """Recorded hashes of files that are still unchanged on disk."""
        out = {}
        for path, (sha, size, mtime) in self.load_state().items():
            try:
                st = (self.work / path).lstat()
            except OSError:
                continue
            if st.st_size == size and st.st_mtime_ns == mtime and not os.path.islink(self.work / path):
                out[path] = sha
        return out

    def sync(self, manifest: dict[str, str], files: dict[str, bytes]) -> list[str]:
        """Apply ``files``, delete what the manifest lacks; return paths still missing/outdated."""
        self.work.mkdir(parents=True, exist_ok=True)
        state = {p: v for p, v in self.load_state().items() if p in manifest}
        for path, data in files.items():
            sha = hashlib.sha256(data).hexdigest()
            if manifest.get(path) != sha:
                raise SyncError(f"{path}: content does not match the manifest")
            st = _write_file(self.work, path, data)
            state[path] = [sha, st.st_size, st.st_mtime_ns]
        _delete_unlisted(self.work, set(manifest))
        self.save_state(state)
        current = self.current_manifest()
        missing = sorted(p for p, sha in manifest.items() if current.get(p) != sha)
        if not missing:
            _mirror_dirs(self.work, manifest)
        return missing


def _write_file(work: Path, rel: str, data: bytes) -> os.stat_result:
    target = work / rel
    for parent in reversed(target.relative_to(work).parents):
        p = work / parent
        if p.is_symlink() or (p.exists() and not p.is_dir()):
            p.unlink()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)
    tmp = target.with_name(target.name + ".sqa-tmp")
    tmp.write_bytes(data)
    tmp.replace(target)
    return target.lstat()


def _delete_unlisted(work: Path, keep: set[str]) -> None:
    """Remove files outside the manifest (except build output) and then empty directories."""
    for dirpath, dirnames, filenames in os.walk(work, topdown=True):
        rel_dir = os.path.relpath(dirpath, work)
        if rel_dir == ".":
            dirnames[:] = [d for d in dirnames if d != OUTDIR]
        for name in filenames:
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            if rel not in keep:
                os.unlink(os.path.join(dirpath, name))
    for dirpath, _dirs, _files in os.walk(work, topdown=False):
        if dirpath != str(work) and not os.path.relpath(dirpath, work).startswith(OUTDIR):
            try:
                os.rmdir(dirpath)
            except OSError:
                pass


def _mirror_dirs(work: Path, manifest: dict[str, str]) -> None:
    """latexmk -outdir: \\include{sec/a} writes sqa-out/sec/a.aux, so the folders must exist."""
    out = work / OUTDIR
    out.mkdir(exist_ok=True)
    for path in manifest:
        parent = Path(path).parent
        if str(parent) != ".":
            (out / parent).mkdir(parents=True, exist_ok=True)


class Registry:
    """Per-project locks (one run per project at a time) and LRU eviction of warm directories."""

    def __init__(self, root: Path, max_warm: int):
        self.root = root
        self.max_warm = max_warm
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}
        self._used: dict[str, float] = {}
        root.mkdir(parents=True, exist_ok=True)
        for child in root.iterdir():
            if child.is_dir() and valid_project_id(child.name):
                self._used[child.name] = child.stat().st_mtime

    def lock(self, pid: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(pid, threading.Lock())

    def touch(self, pid: str) -> None:
        with self._guard:
            self._used[pid] = time.time()

    def evict(self) -> list[str]:
        """Drop the least recently used idle projects beyond ``max_warm``."""
        removed = []
        with self._guard:
            order = sorted(self._used, key=self._used.get)
            excess = len(order) - self.max_warm
            for pid in order:
                if excess <= 0:
                    break
                lock = self._locks.get(pid)
                if lock is not None and lock.locked():
                    continue
                shutil.rmtree(self.root / pid, ignore_errors=True)
                self._used.pop(pid, None)
                self._locks.pop(pid, None)
                removed.append(pid)
                excess -= 1
        return removed

    def drop(self, pid: str) -> None:
        with self.lock(pid):
            shutil.rmtree(self.root / pid, ignore_errors=True)
        with self._guard:
            self._used.pop(pid, None)
