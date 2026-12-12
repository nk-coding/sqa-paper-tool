"""Builds handed to build pods (mode k8s): the input payload, single-use tokens, the posted result.

Each build gets a random id and two tokens. The input token (in an on-demand pod's environment)
fetches the payload once; the output token travels only inside the payload and posts the result
once. Both are compared in constant time and looked up only in their own build, so a token is good
for one build and one use. A pool pod fetches the payload with its claim token instead (``pool.py``);
its build's input token is revoked before any pod could see it.
"""

from __future__ import annotations

import hmac
import os
import secrets
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import transfer
from .sandbox import Limits
from .workspace import _write_file

INPUT_META = "build.json"
OUTPUT_META = "result.json"


def mint() -> str:
    return secrets.token_urlsafe(32)


def token_ok(expected: str | None, given: str | None) -> bool:
    if not expected or not given:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), given.encode("utf-8"))


@dataclass(eq=False)
class Build:
    id: str
    payload: bytes
    input_token: str | None
    output_token: str | None
    done: threading.Event = field(default_factory=threading.Event)
    result: dict | None = None             # result.json of the run, checked
    files: dict[str, bytes] = field(default_factory=dict)
    error: str | None = None               # the pod posted something unusable

    def deliver(self) -> bytes:
        """The payload, handed out once (it holds the output token)."""
        payload, self.payload = self.payload, b""
        return payload


def _checked_result(meta: dict) -> dict:
    exit_code, deleted = meta.get("exit_code"), meta.get("deleted", [])
    if exit_code is not None and not isinstance(exit_code, int):
        raise ValueError("exit_code must be an integer or null")
    if not isinstance(deleted, list):
        raise ValueError("deleted must be a list")
    for name in deleted:
        transfer.split(name)
    return {"exit_code": exit_code, "duration_ms": int(meta.get("duration_ms") or 0),
            "output": str(meta.get("output") or ""), "timed_out": meta.get("timed_out") is True,
            "deleted": deleted}


class Broker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._builds: dict[str, Build] = {}

    def open(self, cmd: list[str], limits: Limits, max_output: int, work: Path, home: Path) -> Build:
        """Register a build: pack the project directory and its home with the command and limits."""
        build_id, output_token = secrets.token_hex(8), mint()
        meta = {"build": build_id, "output_token": output_token, "cmd": cmd, "limits": asdict(limits),
                "max_output": max_output}
        files = [*transfer.tree("work", work), *transfer.tree("home", home)]
        build = Build(build_id, transfer.pack(INPUT_META, meta, files), mint(), output_token)
        with self._lock:
            self._builds[build_id] = build
        return build

    def close(self, build: Build) -> None:
        """Forget a build: its tokens stop working."""
        with self._lock:
            self._builds.pop(build.id, None)
        build.input_token = build.output_token = None

    def revoke_input(self, build: Build) -> None:
        with self._lock:
            build.input_token = None

    def take_input(self, build_id: str, token: str | None) -> bytes | None:
        """The payload for a valid input token (which is then used up); else None."""
        with self._lock:
            build = self._builds.get(build_id)
            if build is None or not token_ok(build.input_token, token):
                return None
            build.input_token = None
            return build.deliver()

    def put_output(self, build_id: str, token: str | None, body: bytes) -> str | None:
        """Accept a build's result once; PermissionError for a bad token, else an error text or None."""
        with self._lock:
            build = self._builds.get(build_id)
            if build is None or not token_ok(build.output_token, token):
                raise PermissionError(build_id)
            build.output_token = None
        try:
            meta, members = transfer.read(body, OUTPUT_META)
            build.result = _checked_result(meta)
            build.files = {m.name: m.data for m in members if m.data is not None}
        except ValueError as exc:
            build.error = f"the build pod posted an unusable result: {exc}"
        build.done.set()
        return build.error


def apply_output(build: Build, roots: dict[str, Path]) -> None:
    """Write a build's changed files into the warm directory and drop what the run deleted.

    Every written file is stamped with this service's clock: ``jobs._collect`` decides which outputs
    are fresh by mtime against the service's clock, and the build pod's node clock must not decide.
    """
    for name, data in build.files.items():
        key, rel = transfer.split(name)
        _write_file(roots[key], rel, data)
        os.utime(roots[key] / rel)
    for name in build.result["deleted"]:
        key, rel = transfer.split(name)
        target = roots[key] / rel
        inside = target.parent.resolve().is_relative_to(roots[key].resolve())
        if inside and (target.is_symlink() or target.is_file()):
            target.unlink()
