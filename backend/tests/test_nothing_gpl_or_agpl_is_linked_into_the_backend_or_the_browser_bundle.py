"""Guard: the tool stays Apache-2.0 (docs/develop/licensing.md), so nothing under the GPL or AGPL is
linked into it: no installed Python distribution of the backend (the release check runs the same on
the built image, Docling extra included: ``python -m sqa_papers.licenses``) and no package that ends
up in the browser bundle (GPL family, LGPL included). LGPL Python packages (psycopg) stay allowed."""

from __future__ import annotations

from importlib import metadata
from pathlib import Path

import pytest

from sqa_papers.licenses import copyleft_distributions, copyleft_npm_packages, declares_copyleft

LOCK = Path(__file__).resolve().parents[2] / "frontend" / "package-lock.json"


def test_no_installed_distribution_declares_the_gpl_or_agpl():
    assert copyleft_distributions() == []


def test_no_package_of_the_browser_bundle_is_in_the_gpl_family():
    assert copyleft_npm_packages(LOCK) == []


def _dist(tmp_path, lines: list[str]) -> metadata.Distribution:
    info = tmp_path / "example-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("\n".join(["Metadata-Version: 2.4", "Name: example", "Version: 1.0",
                                              *lines]) + "\n")
    return metadata.PathDistribution(info)


@pytest.mark.parametrize(("lines", "copyleft"), [
    (["License: Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License"], True),
    (["License-Expression: AGPL-3.0-or-later"], True),
    (["License-Expression: GPL-2.0-or-later"], True),
    (["Classifier: License :: OSI Approved :: GNU General Public License v3 (GPLv3)"], True),
    (["Classifier: License :: OSI Approved :: GNU Affero General Public License v3"], True),
    (["License: GNU General Public License v2"], True),
    (["License-File: licenses/GNU_AFFERO_GPL_3.0.txt"], True),
    (["License-Expression: LGPL-3.0-only"], False),
    (["Classifier: License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)"], False),
    (["Classifier: License :: OSI Approved :: GNU Library or Lesser General Public License (LGPL)"], False),
    (["License-Expression: MPL-2.0"], False),
    (["License: Mozilla Public License 2.0\n        ... the GNU Affero General Public License ..."], False),
    (["Classifier: Topic :: Office/Business :: Affero"], False),
])
def test_the_check_reads_every_place_a_licence_is_declared(tmp_path, lines, copyleft):
    assert declares_copyleft(_dist(tmp_path, lines)) is copyleft


def test_the_npm_check_flags_the_gpl_family_outside_dev_dependencies(tmp_path):
    lock = tmp_path / "package-lock.json"
    lock.write_text('{"packages": {"": {}, "node_modules/a": {"license": "GPL-3.0"}, '
                    '"node_modules/b": {"license": "LGPL-2.1"}, "node_modules/c": {"license": "MIT"}, '
                    '"node_modules/d": {"license": "AGPL-3.0", "dev": true}}}')
    assert copyleft_npm_packages(lock) == ["a GPL-3.0", "b LGPL-2.1"]
