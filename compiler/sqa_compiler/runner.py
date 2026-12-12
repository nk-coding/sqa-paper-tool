"""The build pod's side of mode k8s: ``python3 -m sqa_compiler.runner`` (stdlib only).

1. Marks itself non-dumpable (``prctl(PR_SET_DUMPABLE, 0)``): its ``/proc`` entries then belong to
   root, so TeX, though the same user, can neither read its environment or memory nor attach to it.
2. Fetches its build: an on-demand pod with the input token from its environment
   (``GET …/internal/builds/<id>/input``), a pool pod by long-polling ``GET …/internal/pool/<pod>/claim``
   with its claim token. Either answer is the input tar with the build's command, limits and output
   token. Both tokens are used up before TeX starts; the output token stays in this process only.
3. Unpacks ``work/`` into /work and ``home/`` into its home, runs the command with the ``prlimit``
   prefix and only the ``tex_env`` variables, as the local sandbox modes do.
4. Posts the files the run created or changed, the paths it deleted, exit code, duration and the
   output tail (``POST …/internal/builds/<id>/output``, output token) and exits.
"""

from __future__ import annotations

import ctypes
import json
import os
import signal
import stat
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import transfer
from .build_pod import ENV_BUILD, ENV_POOL, ENV_TOKEN, ENV_URL
from .sandbox import SANDBOX_HOME, SANDBOX_WORK, Limits, execute, local_prefix, tex_env

PR_GET_DUMPABLE, PR_SET_DUMPABLE = 3, 4
RETRY_FOR = 60.0      # seconds to retry an unreachable service (pod network coming up)
CLAIM_TIMEOUT = 75.0  # the service holds a claim at most 55 s
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class Refused(Exception):
    """The service refused a token: nothing to do but exit."""


def set_non_dumpable() -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    zero = ctypes.c_ulong(0)
    if libc.prctl(PR_SET_DUMPABLE, zero, zero, zero, zero) != 0 or \
            libc.prctl(PR_GET_DUMPABLE, zero, zero, zero, zero) != 0:
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_DUMPABLE, 0) failed")


def _call(url: str, token: str, body: bytes | None = None, timeout: float = 60.0,
          retry_for: float = RETRY_FOR) -> tuple[int, bytes]:
    """One request, retried while the service is unreachable; Refused on any HTTP error."""
    give_up = time.monotonic() + retry_for
    while True:
        req = urllib.request.Request(url, data=body, method="POST" if body is not None else "GET")
        req.add_header("Authorization", f"Bearer {token}")
        if body is not None:
            req.add_header("Content-Type", "application/x-tar")
        try:
            with _OPENER.open(req, timeout=timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            raise Refused(f"{url}: HTTP {exc.code}") from exc
        except (urllib.error.URLError, OSError) as exc:
            if time.monotonic() > give_up:
                raise Refused(f"{url}: {exc}") from exc
            time.sleep(1.0)


def fetch(base: str, env: dict[str, str]) -> bytes:
    """The input tar: fetched with the input token, or claimed by a pool pod (long-poll)."""
    if env.get(ENV_BUILD):
        return _call(f"{base}/internal/builds/{env[ENV_BUILD]}/input", env[ENV_TOKEN])[1]
    url = f"{base}/internal/pool/{env[ENV_POOL]}/claim"
    while True:
        # A pool pod waits as long as it lives (activeDeadlineSeconds ends it).
        status, body = _call(url, env[ENV_TOKEN], timeout=CLAIM_TIMEOUT, retry_for=float("inf"))
        if status == 200:
            return body


def unpack(members: list[transfer.Member], roots: dict[str, Path]) -> None:
    """Write the build's trees with their original mtimes (latexmk compares them)."""
    for member in members:
        key, rel = transfer.split(member.name)
        target = roots[key] / rel
        if member.data is None:
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(member.data)
        os.utime(target, (member.mtime, member.mtime))


def snapshot(roots: dict[str, Path]) -> dict[str, tuple[int, int, Path]]:
    """{"work/…": (size, mtime_ns, path)} of every regular file (symlinks never travel back)."""
    seen = {}
    for key, root in roots.items():
        for name, path in transfer.tree(key, root):
            st = path.lstat()
            if stat.S_ISREG(st.st_mode):
                seen[name] = (st.st_size, st.st_mtime_ns, path)
    return seen


def run_build(meta: dict, roots: dict[str, Path]) -> tuple[dict, list[tuple[str, Path]]]:
    """Run the command; the result JSON and the files to post back."""
    before = snapshot(roots)
    limits = Limits(**meta["limits"])
    argv = local_prefix(limits) + [str(part) for part in meta["cmd"]]
    run = execute(argv, tex_env(str(roots["home"])), str(roots["work"]), limits.timeout,
                  int(meta["max_output"]))
    after = snapshot(roots)
    files = [(name, sig[2]) for name, sig in after.items() if before.get(name) != sig]
    result = {"exit_code": run.exit_code, "duration_ms": run.duration_ms, "output": run.output,
              "timed_out": run.timed_out, "deleted": sorted(set(before) - set(after))}
    return result, files


def main() -> int:
    set_non_dumpable()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # PID 1 ignores SIGTERM without a handler
    env = {name: os.environ.pop(name, "") for name in (ENV_URL, ENV_BUILD, ENV_POOL, ENV_TOKEN)}
    roots = {"work": Path(os.environ.get("COMPILER_RUNNER_WORK", SANDBOX_WORK)),
             "home": Path(os.environ.get("COMPILER_RUNNER_HOME", SANDBOX_HOME))}
    for root in roots.values():
        root.mkdir(parents=True, exist_ok=True)
    base = env[ENV_URL].rstrip("/")
    try:
        meta, members = transfer.read(fetch(base, env), "build.json")
        unpack(members, roots)
        del members
        result, files = run_build(meta, roots)
        body = transfer.pack("result.json", result, files)
        _call(f"{base}/internal/builds/{meta['build']}/output", meta["output_token"], body)
    except Refused as exc:
        print(f"sqa-compiler runner: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"exit_code": result["exit_code"], "duration_ms": result["duration_ms"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
