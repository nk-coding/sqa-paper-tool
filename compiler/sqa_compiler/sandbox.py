"""Run TeX tools sandboxed: bwrap (no network, read-only system, only the project writable) +
prlimit (as/cpu/fsize/nproc) + wall-clock timeout; kpathsea paranoid open modes and restricted shell
escape (``latexminted`` only).

bwrap needs unprivileged user namespaces. Inside Docker that means a seccomp profile that allows
``unshare``/``clone(CLONE_NEWUSER)``/``mount``/``pivot_root`` (``infra/seccomp/sqa-compiler.json``),
an AppArmor profile that allows ``userns`` (Ubuntu ≥ 23.10 hosts restrict unconfined user
namespaces), and an unmasked /proc for a fresh procfs (``--disable-userns`` writes the sandbox's
``user.max_user_namespaces``). ``COMPILER_SANDBOX`` is ``bwrap`` (default), ``k8s`` or ``none``;
the sandbox fails closed:

    bwrap        new user/pid/net/ipc/uts namespaces, fresh /proc, no nested user namespaces
    bwrap-proc   same, but the container's /proc is bind-mounted read-only (masked /proc)
    unavailable  COMPILER_SANDBOX=bwrap but neither works: /health is not ok, every job is refused
                 with ``BWRAP_REQUIRED`` (never a silent fallback); or ``none`` outside
                 ``APP_ENV=development|test`` (``NONE_REFUSED``)
    none         only when COMPILER_SANDBOX=none is set explicitly and APP_ENV is development or
                 test: no namespaces (prlimit, timeout, paranoid kpathsea, restricted shell
                 escape); single-tenant development only

bwrap itself is for trusted users only (ADR 4): one long-lived container holds every project's warm
directory, so a kernel exploit from a build crosses projects. It logs ``TRUSTED_USERS_ONLY`` at start.
    k8s          only when COMPILER_SANDBOX=k8s is set: every run in a build pod of its own (``k8s.py``);
                 ``unavailable`` with the reason when the pod cannot create pods (never a fallback)
"""

from __future__ import annotations

import logging
import os
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .config import Config, load

log = logging.getLogger("sqa_compiler.sandbox")

SANDBOX_WORK = "/work"
SANDBOX_HOME = "/tmp/home"
# Font/Lua caches (luaotfload names database etc.) built once at image build time; copied into
# each project's private home so the first lualatex run does not rebuild them (~10 s).
TEXMFVAR_SEED = Path(os.environ.get("COMPILER_TEXMFVAR_SEED", "/opt/texmf-var-seed"))
_SYSTEM_RO = ("/usr", "/etc", "/var/cache/fontconfig")
UNAVAILABLE = "unavailable"
# The one program a document may start (restricted shell escape): minted 3's latexminted.
SHELL_ESCAPE_COMMANDS = "latexminted"
BWRAP_REQUIRED = (
    "The LaTeX sandbox (bubblewrap) cannot create user namespaces in the compiler container, so "
    "compiling is disabled. Run the container with a seccomp profile that allows unshare/clone/mount/"
    "pivot_root (infra/seccomp/sqa-compiler.json), a writable /proc/sys (systempaths=unconfined; "
    "--disable-userns needs it) and, on Ubuntu >= 23.10 hosts, the AppArmor profile "
    "infra/apparmor/sqa-compiler (apparmor=sqa-compiler). COMPILER_SANDBOX=none disables the sandbox "
    "and is only acceptable for a single-tenant development setup (APP_ENV=development or test)."
)
# Where sandbox none may run at all (ADR 4 "Scope"): the APP_ENV values of a development setup.
NONE_ENVS = ("development", "test")
NONE_REFUSED = (
    "COMPILER_SANDBOX=none runs TeX without any sandbox and is refused unless APP_ENV is development or "
    "test (APP_ENV is {!r}). Compiling is disabled. Use bwrap (trusted users only) or the Helm chart's "
    "mode k8s."
)
TRUSTED_USERS_ONLY = (
    "sandbox {}: one container holds every project's warm directory, so this mode is for TRUSTED USERS "
    "ONLY (a kernel exploit from a document crosses projects). Instances with untrusted editors, share "
    "links or external tokens belong on the Helm chart's mode k8s (docs/develop/decisions/0004)."
)
NO_SANDBOX_WARNING = (
    "COMPILER_SANDBOX=none: TeX runs WITHOUT a namespace sandbox (only prlimit, timeout, paranoid "
    "kpathsea, restricted shell escape); documents can read files of the container and other projects. "
    "Single-tenant development only."
)
_USRMERGE = (("usr/bin", "/bin"), ("usr/sbin", "/sbin"), ("usr/lib", "/lib"), ("usr/lib64", "/lib64"))


@dataclass(frozen=True)
class Limits:
    timeout: int
    mem_mb: int
    cpu_seconds: int
    fsize_mb: int
    nproc: int
    nice: int = 0             # > 0: run below normal CPU priority (background position builds)


@dataclass
class RunResult:
    exit_code: int | None     # None = killed on timeout
    duration_ms: int
    output: str               # combined stdout/stderr (tail)
    timed_out: bool


def tex_env(home: str) -> dict[str, str]:
    """Environment for every TeX tool run: paranoid file access, restricted shell escape that allows
    ``latexminted`` only (minted's Pygments helper, built for restricted mode; nothing else runs),
    long log lines."""
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": home,
        "LANG": "C.UTF-8",
        "TEXMFVAR": f"{home}/texmf-var",
        "TEXMFCACHE": f"{home}/texmf-var",
        "TEXMFCONFIG": f"{home}/texmf-config",
        "openin_any": "p",
        "openout_any": "p",
        "shell_escape": "p",
        "shell_escape_commands": SHELL_ESCAPE_COMMANDS,
        "max_print_line": "10000",
        "error_line": "254",
        "half_error_line": "238",
    }


def project_home_path(workdir: Path) -> Path:
    return workdir.parent / "home"


def project_home(workdir: Path) -> Path:
    """Per-project writable HOME/TEXMFVAR next to (not inside) the project tree (made on first use)."""
    home = project_home_path(workdir)
    if not home.is_dir():
        home.mkdir(parents=True)
        if TEXMFVAR_SEED.is_dir():
            shutil.copytree(TEXMFVAR_SEED, home / "texmf-var", symlinks=False)
    return home


def _system_binds() -> list[str]:
    args: list[str] = []
    for path in _SYSTEM_RO:
        args += ["--ro-bind-try", path, path]
    for target, link in _USRMERGE:
        if os.path.islink(link):
            args += ["--symlink", target, link]
        elif os.path.isdir(link):
            args += ["--ro-bind", link, link]
    return args


def bwrap_prefix(mode: str, workdir: Path) -> list[str]:
    """bwrap argv up to (not including) the command; ``mode`` is ``bwrap`` or ``bwrap-proc``.
    ``--disable-userns`` (with the ``--unshare-user`` it requires): nothing in the sandbox can create
    a further user namespace, the usual door to kernel bugs in mount and netfilter code."""
    proc = ["--proc", "/proc"] if mode == "bwrap" else ["--ro-bind", "/proc", "/proc"]
    return [
        "bwrap", "--unshare-all", "--unshare-user", "--disable-userns", "--die-with-parent",
        "--new-session", "--clearenv",
        *_system_binds(), "--tmpfs", "/tmp", "--dev", "/dev", *proc,
        "--bind", str(workdir), SANDBOX_WORK, "--chdir", SANDBOX_WORK,
    ]


def prlimit_prefix(limits: Limits) -> list[str]:
    mb = 1024 * 1024
    return [
        "prlimit", f"--as={limits.mem_mb * mb}", f"--cpu={limits.cpu_seconds}",
        f"--fsize={limits.fsize_mb * mb}", f"--nproc={limits.nproc}", "--core=0", "--",
    ]


def local_prefix(limits: Limits) -> list[str]:
    """``nice`` (background runs) and ``prlimit`` before the command, in every mode."""
    return (["nice", "-n", str(limits.nice)] if limits.nice > 0 else []) + prlimit_prefix(limits)


def execute(argv: list[str], env: dict, cwd: str, timeout: int, max_output: int) -> RunResult:
    """Run ``argv`` in its own session; kill the whole group after ``timeout`` seconds."""
    started = time.monotonic()
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            start_new_session=True)
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_group(proc.pid)
        out, _ = proc.communicate()
    duration = int((time.monotonic() - started) * 1000)
    text = out.decode("utf-8", "replace")[-max_output:]
    return RunResult(None if timed_out else proc.returncode, duration, text, timed_out)


class Sandbox:
    def __init__(self, mode: str, reason: str = ""):
        self.mode = mode  # bwrap | bwrap-proc | none | k8s | unavailable
        self._reason = reason or (BWRAP_REQUIRED if mode == UNAVAILABLE else "")

    @property
    def available(self) -> bool:
        return self.mode != UNAVAILABLE

    @property
    def reason(self) -> str:
        """Why the sandbox is unavailable (sent with every refusal and by /health)."""
        return self._reason

    def start(self) -> None:
        """Background parts of the mode (k8s: internal port, pod pool); nothing for local modes."""

    def health_info(self) -> dict:
        """Extra fields for ``GET /health``."""
        return {}

    @property
    def cwd_in_sandbox(self) -> str | None:
        return SANDBOX_WORK if self.mode != "none" else None

    def argv(self, workdir: Path, cmd: list[str], limits: Limits) -> tuple[list[str], dict, str]:
        """Full argv, the environment for Popen, and the cwd for Popen."""
        if not self.available:
            raise RuntimeError(self.reason)
        home = project_home(workdir)
        prefix = local_prefix(limits)
        if self.mode == "none":
            return prefix + cmd, tex_env(str(home)), str(workdir)
        env_args: list[str] = []
        for key, value in tex_env(SANDBOX_HOME).items():
            env_args += ["--setenv", key, value]
        argv = (prefix + bwrap_prefix(self.mode, workdir)
                + ["--bind", str(home), SANDBOX_HOME] + env_args + ["--", *cmd])
        return argv, {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}, str(workdir)

    def run(self, workdir: Path, cmd: list[str], limits: Limits, max_output: int) -> RunResult:
        argv, env, cwd = self.argv(workdir, cmd, limits)
        return execute(argv, env, cwd, limits.timeout, max_output)


def _kill_group(pid: int) -> None:
    """Kill the whole process group; under bwrap --die-with-parent takes the namespace with it."""
    try:
        os.killpg(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _try_mode(mode: str, scratch: Path) -> bool:
    scratch.mkdir(parents=True, exist_ok=True)
    cmd = bwrap_prefix(mode, scratch) + ["--", "sh", "-c", "test -w /work && ! test -w /usr"]
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.info("sandbox probe %s: %s", mode, exc)
        return False
    if res.returncode != 0:
        log.info("sandbox probe %s failed: %s", mode, res.stderr.decode("utf-8", "replace").strip())
    return res.returncode == 0


def probe(wanted: str, scratch: Path, cfg: Config | None = None) -> Sandbox:
    """Pick the sandbox mode. ``none`` only when asked for explicitly; ``k8s`` checks the Kubernetes
    API (``k8s.probe``); ``bwrap`` (also any unknown value) tries bwrap, then bwrap-proc. Each fails
    closed (mode ``unavailable``)."""
    if wanted == "none":
        app_env = os.environ.get("APP_ENV", "production").strip().lower() or "production"
        if app_env not in NONE_ENVS:
            reason = NONE_REFUSED.format(app_env)
            log.error(reason)
            return Sandbox(UNAVAILABLE, reason)
        log.warning(NO_SANDBOX_WARNING)
        return Sandbox("none")
    if wanted == "k8s":
        from . import k8s

        return k8s.probe(cfg or load())
    if wanted != "bwrap":
        log.error("COMPILER_SANDBOX=%r is not bwrap, k8s or none; treating it as bwrap", wanted)
    for mode in ("bwrap", "bwrap-proc"):
        if _try_mode(mode, scratch / "probe"):
            log.info("sandbox: %s", mode)
            log.warning(TRUSTED_USERS_ONLY.format(mode))
            return Sandbox(mode)
    log.error(BWRAP_REQUIRED)
    return Sandbox(UNAVAILABLE)
