"""Build git trees from in-memory files with plumbing (temp index, no working tree)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from . import git


def build(repo: Path, files: dict[str, bytes]) -> str:
    """Write blobs for ``{path: data}`` and return the sha of the resulting tree."""
    if not files:
        return git.EMPTY_TREE
    names = sorted(files)
    with tempfile.TemporaryDirectory(prefix="sqa-git-") as tmp:
        tmpdir = Path(tmp)
        paths = []
        for i, name in enumerate(names):
            target = tmpdir / f"f{i}"
            target.write_bytes(files[name])
            paths.append(str(target))
        shas = git.text(repo, "hash-object", "-w", "--no-filters", "--stdin-paths",
                        input="\n".join(paths).encode()).split()
        info = b"".join(f"100644 {sha}\t".encode() + name.encode() + b"\0" for sha, name in zip(shas, names,
                                                                                         strict=True))
        env = {"GIT_INDEX_FILE": str(tmpdir / "index")}
        git.run(repo, "update-index", "-z", "--add", "--index-info", input=info, env=env)
        return git.text(repo, "write-tree", env=env)


def changed_paths(repo: Path, old_tree: str, new_tree: str) -> list[str]:
    out = git.run(repo, "diff-tree", "-r", "-z", "--name-only", old_tree, new_tree)
    return [p.decode("utf-8", errors="replace") for p in out.split(b"\0") if p]
