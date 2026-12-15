"""Guards for ADR 4 "Compose and dev": every bwrap run passes ``--disable-userns`` (with the
``--unshare-user`` it requires; bubblewrap >= 0.8, the image ships 0.13), so nothing a document starts
can create a further user namespace, and the probe that picks the mode runs the same argv, so a host
where that does not work fails closed. The compose files run the compiler under the seccomp profile
``infra/seccomp/sqa-compiler.json`` instead of ``seccomp=unconfined``: it allows what bwrap needs
(unshare, clone, mount, umount2, pivot_root, chroot) and denies what Docker's default profile denies
that neither bwrap nor TeX uses."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "compiler"))

from sqa_compiler import sandbox  # noqa: E402

PROFILE = ROOT / "infra" / "seccomp" / "sqa-compiler.json"
COMPOSE = [ROOT / "infra" / "docker-compose.yaml", ROOT / "infra" / "docker-compose.dev.yaml"]
MUST_DENY = {"ptrace", "process_vm_readv", "process_vm_writev", "add_key", "request_key", "keyctl", "bpf",
             "perf_event_open", "userfaultfd", "io_uring_setup", "kexec_load", "kexec_file_load",
             "init_module", "finit_module", "delete_module", "fsopen", "fsconfig", "fsmount", "setns",
             "open_by_handle_at", "reboot", "swapon", "acct", "clock_settime", "iopl", "ioperm"}
BWRAP_NEEDS = {"unshare", "clone", "clone3", "mount", "umount2", "pivot_root", "chroot", "prctl", "capset"}


def test_every_bwrap_run_disables_nested_user_namespaces(tmp_path):
    for mode in ("bwrap", "bwrap-proc"):
        argv = sandbox.bwrap_prefix(mode, tmp_path)
        assert "--disable-userns" in argv and "--unshare-user" in argv and "--unshare-all" in argv
    run = sandbox.Sandbox("bwrap").argv(tmp_path / "work", ["latexmk"], sandbox.Limits(10, 512, 10, 8, 64))[0]
    assert run[run.index("bwrap"):].count("--disable-userns") == 1


def test_the_mode_probe_runs_the_same_argv(tmp_path, monkeypatch):
    seen = []

    def fake_run(cmd, **_):
        seen.append(cmd)
        raise OSError("no bwrap here")

    monkeypatch.setattr(sandbox.subprocess, "run", fake_run)
    assert sandbox.probe("bwrap", tmp_path).mode == sandbox.UNAVAILABLE
    assert seen and all("--disable-userns" in cmd for cmd in seen)


def _denied(profile: dict) -> set[str]:
    return {name for rule in profile["syscalls"] if rule["action"] in ("SCMP_ACT_ERRNO", "SCMP_ACT_KILL")
            for name in rule["names"]}


def test_the_seccomp_profile_denies_the_dangerous_calls_and_keeps_what_bwrap_needs():
    profile = json.loads(PROFILE.read_text())
    assert profile["defaultAction"] == "SCMP_ACT_ALLOW"
    assert set(profile["architectures"]) == {"SCMP_ARCH_X86_64", "SCMP_ARCH_AARCH64"}  # no 32-bit compat
    denied = _denied(profile)
    assert MUST_DENY <= denied, MUST_DENY - denied
    assert not BWRAP_NEEDS & denied
    assert all(rule.get("errnoRet") == 1 for rule in profile["syscalls"])


def test_compose_runs_the_compiler_under_the_profile_never_unconfined_seccomp():
    for path in COMPOSE:
        text = path.read_text()
        assert not re.search(r"seccomp[=:]\s*unconfined", text), path.name
        assert "- seccomp=./seccomp/sqa-compiler.json" in text, path.name
        assert (path.parent / "seccomp" / "sqa-compiler.json").is_file()
