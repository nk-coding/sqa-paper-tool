"""Compiler settings from the environment (all optional)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    host: str
    port: int
    work_root: Path
    sandbox: str            # bwrap (default) | none (explicit opt-out, single-tenant only)
    allow_lualatex_unsandboxed: bool  # lualatex in sandbox "none" (LuaTeX io.open reads any path)
    max_timeout: int        # seconds; the request's timeout is capped at this
    mem_mb: int             # RLIMIT_AS per process
    cpu_seconds: int        # RLIMIT_CPU per process
    fsize_mb: int           # RLIMIT_FSIZE (largest file a run may write)
    nproc: int              # RLIMIT_NPROC (fork-bomb guard; counts the whole uid)
    max_warm: int           # warm project directories kept (LRU)
    max_body_mb: int        # largest request body (tar of changed files)
    max_parallel: int       # concurrent compiles across projects
    max_log_kb: int         # log/blg/stdout returned per run


def load() -> Config:
    return Config(
        host=os.environ.get("COMPILER_HOST", "0.0.0.0"),
        port=_int("COMPILER_PORT", 8060),
        work_root=Path(os.environ.get("COMPILER_WORK_ROOT", "/var/lib/compiler")).resolve(),
        sandbox=os.environ.get("COMPILER_SANDBOX", "bwrap").strip().lower() or "bwrap",
        allow_lualatex_unsandboxed=os.environ.get("COMPILER_ALLOW_LUALATEX_UNSANDBOXED", "") == "1",
        max_timeout=_int("COMPILER_MAX_TIMEOUT", 300),
        mem_mb=_int("COMPILER_MEM_MB", 4096),
        cpu_seconds=_int("COMPILER_CPU_SECONDS", 240),
        fsize_mb=_int("COMPILER_FSIZE_MB", 512),
        nproc=_int("COMPILER_NPROC", 512),
        max_warm=_int("COMPILER_MAX_WARM", 50),
        max_body_mb=_int("COMPILER_MAX_BODY_MB", 256),
        max_parallel=_int("COMPILER_MAX_PARALLEL", 2),
        max_log_kb=_int("COMPILER_MAX_LOG_KB", 2048),
    )
