"""Guards for the compile service (compiler/sqa_compiler, stdlib only): warm-directory sync by
manifest, path safety, SyncTeX path rewriting, texcount parsing, LRU eviction, sandbox argv."""

from __future__ import annotations

import gzip
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "compiler"))

from sqa_compiler import outputs, sandbox, workspace  # noqa: E402

from sqa_papers.builds import client  # noqa: E402


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_unsafe_paths_and_the_output_folder_are_refused():
    for bad in ("../x.tex", "a/../../x", "/etc/passwd", ".sqa-request.json", "sqa-out/output.pdf",
                "a//b", "a\\b", ""):
        with pytest.raises(workspace.SyncError):
            workspace.safe_path(bad)
    assert workspace.safe_path("sections/intro.tex") == "sections/intro.tex"
    assert not workspace.valid_project_id("../etc")


def test_sync_writes_changes_deletes_unlisted_files_and_reports_missing(tmp_path):
    project = workspace.Project(tmp_path, "p1")
    main, intro = b"\\input{sec/intro}", b"Hello"
    manifest = {"main.tex": _sha(main), "sec/intro.tex": _sha(intro)}
    assert project.sync(manifest, {"main.tex": main}) == ["sec/intro.tex"]
    assert project.sync(manifest, {"sec/intro.tex": intro}) == []
    assert (project.work / "sqa-out" / "sec").is_dir()  # \include targets in -outdir
    assert project.current_manifest() == manifest

    (project.work / "stray.tex").write_text("x")  # e.g. written by filecontents
    (project.work / "sec" / "intro.tex").write_bytes(b"changed by a run")
    del manifest["main.tex"]
    assert project.sync(manifest, {}) == ["sec/intro.tex"]
    assert not (project.work / "main.tex").exists() and not (project.work / "stray.tex").exists()


def test_sync_refuses_content_that_does_not_match_its_hash(tmp_path):
    project = workspace.Project(tmp_path, "p2")
    with pytest.raises(workspace.SyncError):
        project.sync({"main.tex": _sha(b"a")}, {"main.tex": b"b"})


def test_the_backend_request_tar_round_trips_through_the_service_reader():
    body = client.request_tar({"main": "main.tex", "manifest": {"main.tex": _sha(b"x")}}, {"main.tex": b"x"})
    request, files = workspace.read_request_tar(body)
    assert request["main"] == "main.tex" and files == {"main.tex": b"x"}


def test_synctex_inputs_become_project_relative():
    raw = b"SyncTeX Version:1\nInput:1:/work/./main.tex\nInput:2:/usr/share/x.sty\nInput:3:/work/sec/a.tex\n"
    out = gzip.decompress(outputs.rewrite_synctex(gzip.compress(raw), ["/work", "/var/lib/c/p/work"]))
    assert out.split(b"\n")[1:4] == [b"Input:1:main.tex", b"Input:2:/usr/share/x.sty", b"Input:3:sec/a.tex"]


TEXCOUNT = """File: main.tex
Encoding: utf8
Sum count: 8
Words in text: 3
Words in headers: 1
Words outside text (captions, etc.): 2
Number of headers: 1
Number of math inlines: 1
Number of math displayed: 1

Included file: ./sec/a.tex
Words in text: 4
Words in headers: 0

File(s) total: main.tex
Words in text: 7
Words in headers: 1
Words outside text (captions, etc.): 2
Number of math inlines: 1
Number of math displayed: 1
"""


def test_texcount_output_becomes_totals_and_per_file_counts():
    counts = outputs.parse_texcount(TEXCOUNT, ["/work"])
    assert (counts["words"], counts["headers"], counts["captions"]) == (7, 1, 2)
    assert (counts["math_inline"], counts["math_display"]) == (1, 1)
    assert [(f["path"], f["words"]) for f in counts["per_file"]] == [("main.tex", 3), ("sec/a.tex", 4)]


def test_least_recently_used_idle_projects_are_evicted(tmp_path):
    reg = workspace.Registry(tmp_path, max_warm=2)
    for pid in ("a", "b", "c"):
        (tmp_path / pid).mkdir()
        reg.touch(pid)
    with reg.lock("a"):  # busy projects stay
        assert reg.evict() == ["b"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a", "c"]


def test_the_sandbox_is_offline_read_only_and_paranoid(tmp_path):
    work = tmp_path / "p" / "work"
    work.mkdir(parents=True)
    limits = sandbox.Limits(timeout=10, mem_mb=1024, cpu_seconds=10, fsize_mb=10, nproc=64)
    argv, _env, _cwd = sandbox.Sandbox("bwrap").argv(work, ["latexmk"], limits)
    joined = " ".join(argv)
    assert argv[0] == "prlimit" and "--unshare-all" in argv and "--die-with-parent" in argv
    assert f"--bind {work} /work" in joined and "--ro-bind-try /usr /usr" in joined
    assert "--setenv openout_any p" in joined and "--setenv shell_escape p" in joined
    assert "--setenv shell_escape_commands latexminted" in joined, "restricted: minted's helper only"
    assert str(tmp_path) not in joined.replace(str(work), "").replace(str(tmp_path / "p" / "home"), "")
    from sqa_compiler import jobs

    cmd = jobs.latexmk_cmd("lualatex", "main.tex")
    assert {"-norc", "-shell-restricted", "-lualatex", "-synctex=1"} <= set(cmd)
    assert "-shell-escape" not in cmd and "-no-shell-escape" not in cmd
