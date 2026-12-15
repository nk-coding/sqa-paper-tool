"""Guards: a release's version is its git tag. The repo stays at 0.0.0-dev (chart, ``__version__``)
and 0.0.0 (package metadata), so nobody bumps it by hand; on a vX.Y.Z tag CI's
``scripts/stamp-version.sh`` writes X.Y.Z into the chart's version and appVersion and the backend's
and compiler's ``__version__``, and refuses anything that is not vX.Y.Z (docs/develop/deployment.md,
"Releases")."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHART = "infra/helm/sqa-paper-tool/Chart.yaml"
STAMPED = (CHART, "backend/src/sqa_papers/__init__.py", "compiler/sqa_compiler/__init__.py")


def _versions(root: Path) -> list[str]:
    chart = (root / CHART).read_text()
    found = [re.search(r"^version: (.*)$", chart, re.M)[1],
             re.search(r'^appVersion: "(.*)"$', chart, re.M)[1]]
    for f in STAMPED[1:]:
        found.append(re.search(r'^__version__ = "([^"]*)"', (root / f).read_text(), re.M)[1])
    return found


def _stamp(root: Path, tag: str) -> subprocess.CompletedProcess:
    return subprocess.run(["sh", str(ROOT / "scripts/stamp-version.sh"), tag],
                          env={**os.environ, "ROOT": str(root)}, capture_output=True, text=True, timeout=30)


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    for f in STAMPED:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / f, tmp_path / f)
    return tmp_path


def test_the_repo_carries_the_dev_version_everywhere():
    assert _versions(ROOT) == ["0.0.0-dev"] * 4
    assert tomllib.loads((ROOT / "backend/pyproject.toml").read_text())["project"]["version"] == "0.0.0"
    assert json.loads((ROOT / "frontend/package.json").read_text())["version"] == "0.0.0"


def test_a_release_tag_is_stamped_into_chart_backend_and_compiler(tree):
    done = _stamp(tree, "v1.20.3")
    assert done.returncode == 0, done.stderr
    assert _versions(tree) == ["1.20.3"] * 4
    chart = (tree / CHART).read_text()
    assert "version: 1.20.3\n" in chart and 'appVersion: "1.20.3"' in chart


@pytest.mark.parametrize("tag", ["", "1.2.3", "v1.2", "v1.2.3-rc1", "v01.2.3", "v1.2.3/x", "v1.2.3\nv"])
def test_anything_but_vxyz_is_refused_and_changes_nothing(tree, tag):
    before = {f: (tree / f).read_text() for f in STAMPED}
    done = _stamp(tree, tag)
    assert done.returncode != 0 and "not a release tag" in done.stderr
    assert {f: (tree / f).read_text() for f in STAMPED} == before
