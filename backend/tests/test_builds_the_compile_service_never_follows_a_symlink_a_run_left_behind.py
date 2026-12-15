"""Guards for the compile service outside its sandbox (security review 2026-12, finding H5): a run
writes the project directory and its home, and the service, in its own mount namespace, must never
follow a symlink it left there. ``sqa-out/output.blg -> <other project>/work/main.tex`` must not come
back as this project's build log, a planted temp-file or directory symlink must not redirect the next
sync's write into another project, and after a run no symlink or special file is left
(compiler/sqa_compiler/nofollow.py, docs/develop/compile.md "Warm directories")."""

from __future__ import annotations

import hashlib
import os
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "compiler"))

from sqa_compiler import broker, jobs, transfer, workspace  # noqa: E402
from sqa_compiler.sandbox import Limits, RunResult, Sandbox  # noqa: E402

SECRET = b"\\documentclass{article} the other project's secret draft"
LIMITS = Limits(timeout=5, mem_mb=64, cpu_seconds=5, fsize_mb=1, nproc=4)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _victim(root: Path) -> Path:
    """Another project's warm directory with its main file."""
    other = workspace.Project(root, "other")
    assert other.sync({"main.tex": _sha(SECRET)}, {"main.tex": SECRET}) == []
    return other.work / "main.tex"


class PlantingSandbox(Sandbox):
    """Stands in for a run: ``plant(workdir)`` is what the document left behind."""

    def __init__(self, plant):
        super().__init__("none")
        self.plant = plant

    def run(self, workdir: Path, cmd: list[str], limits: Limits, max_output: int) -> RunResult:
        self.plant(workdir)
        return RunResult(0, 1, "", False)


def _leftovers(root: Path) -> list[str]:
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        for name in [*dirnames, *filenames]:
            mode = os.lstat(os.path.join(dirpath, name)).st_mode
            if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                found.append(os.path.relpath(os.path.join(dirpath, name), root))
    return found


def _point_outputs_at(target: Path, out: Path) -> None:
    for ext in ("pdf", "log", "blg", "synctex.gz", "sqapos"):
        (out / f"output.{ext}").unlink(missing_ok=True)
        (out / f"output.{ext}").symlink_to(target)


def test_an_output_symlinked_to_another_projects_file_is_not_returned(tmp_path):
    secret = _victim(tmp_path)
    work = workspace.Project(tmp_path, "p").work
    (work / "sqa-out").mkdir(parents=True)
    _point_outputs_at(secret, work / "sqa-out")
    assert jobs._collect(Sandbox("none"), work, 0.0, 4096) == {}

    (work / "sqa-out" / "output.log").unlink()
    os.mkfifo(work / "sqa-out" / "output.log")  # would block a plain open()
    assert jobs._collect(Sandbox("none"), work, 0.0, 4096) == {}

    os.rename(work / "sqa-out", work / "old-out")
    (work / "sqa-out").symlink_to(secret.parent)  # the whole output folder pointing elsewhere
    (secret.parent / "output.log").write_bytes(SECRET)
    assert jobs._collect(Sandbox("none"), work, 0.0, 4096) == {}


def test_a_compile_whose_run_planted_symlinks_returns_none_of_their_targets(tmp_path):
    secret = _victim(tmp_path)
    project = workspace.Project(tmp_path, "p")
    project.sync({"main.tex": _sha(b"x")}, {"main.tex": b"x"})

    def plant(work: Path) -> None:
        _point_outputs_at(secret, work / "sqa-out")
        (work / "linked-dir").symlink_to(secret.parent)
        (work.parent / "home").mkdir(exist_ok=True)
        (work.parent / "home" / "cache").symlink_to(secret)
        os.mkfifo(work / "pipe")

    result, files = jobs.compile_project(PlantingSandbox(plant), project.work, "pdflatex", "main.tex",
                                         LIMITS, 4096)
    assert files == {} and result["status"] == "failed"
    assert _leftovers(project.base) == []
    assert secret.read_bytes() == SECRET and (secret.parent / "main.tex").exists()


def test_a_planted_temp_file_or_directory_symlink_does_not_redirect_a_sync_write(tmp_path):
    secret = _victim(tmp_path)
    project = workspace.Project(tmp_path, "p")
    old = {"main.tex": b"v1", "sec/a.tex": b"a1"}
    assert project.sync({p: _sha(d) for p, d in old.items()}, old) == []
    work = project.work
    (work / "main.tex.sqa-tmp").symlink_to(secret)  # the temp name an older service used
    (work / "main.tex").unlink()
    (work / "main.tex").symlink_to(secret)
    os.rename(work / "sec", work / "sec-old")
    (work / "sec").symlink_to(secret.parent)  # a directory of the project pointing elsewhere
    (work / "sqa-out" / "sec").rmdir()
    (work / "sqa-out" / "sec").symlink_to(secret.parent)

    new = {"main.tex": b"v2", "sec/a.tex": b"a2"}
    missing = project.sync({p: _sha(d) for p, d in new.items()}, new)
    assert secret.read_bytes() == SECRET, "the sync wrote through a symlink into another project"
    assert missing == []
    assert sorted(os.listdir(secret.parent)) == ["main.tex", "sqa-out"]
    assert (work / "main.tex").read_bytes() == b"v2" and not (work / "main.tex").is_symlink()
    assert (work / "sec" / "a.tex").read_bytes() == b"a2" and not (work / "sec").is_symlink()
    assert _leftovers(work) == [] and not (work / "sec-old").exists()


def test_the_manifest_and_unlisted_deletes_do_not_look_through_a_symlinked_directory(tmp_path):
    secret = _victim(tmp_path)
    project = workspace.Project(tmp_path, "p")
    assert project.sync({"main.tex": _sha(SECRET)}, {"main.tex": SECRET}) == []
    st = (project.work / "main.tex").stat()
    os.utime(secret, ns=(st.st_atime_ns, st.st_mtime_ns))
    (project.work / "main.tex").unlink()
    (project.work / "main.tex").symlink_to(secret)  # same size and mtime, but not ours
    (project.work / "stray").symlink_to(secret.parent)
    assert project.current_manifest() == {}
    assert project.sync({"main.tex": _sha(SECRET)}, {}) == ["main.tex"]
    assert secret.read_bytes() == SECRET and not (project.work / "stray").exists()


def test_build_pod_results_are_written_and_deleted_without_following_links(tmp_path):
    secret = _victim(tmp_path)
    work, home = tmp_path / "p" / "work", tmp_path / "p" / "home"
    work.mkdir(parents=True)
    home.mkdir()
    (work / "sub").symlink_to(secret.parent)
    (work / "gone").symlink_to(secret.parent)
    build = broker.Build("b", b"", None, None)
    build.files = {"work/sub/x.tex": b"new"}
    build.result = {"deleted": ["work/gone/main.tex"]}
    broker.apply_output(build, {"work": work, "home": home})
    assert secret.read_bytes() == SECRET and not (secret.parent / "x.tex").exists()
    assert (work / "sub" / "x.tex").read_bytes() == b"new" and not (work / "sub").is_symlink()

    body = transfer.pack("build.json", {}, [("work/linked", work / "gone"), ("work/main", secret)])
    _meta, members = transfer.read(body, "build.json")
    assert [m.name for m in members] == ["work/main"]  # the symlink itself is never packed
