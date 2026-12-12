"""Guard: the backend ships nothing under the AGPL (docs/develop/licensing.md). Every installed
distribution's licence metadata is checked; the release check runs the same on the built image,
Docling extra included (``python -m sqa_papers.licenses``)."""

from __future__ import annotations

from importlib import metadata

import pytest

from sqa_papers.licenses import agpl_distributions, declares_agpl


def test_no_installed_distribution_declares_the_agpl():
    assert agpl_distributions() == []


def _dist(tmp_path, lines: list[str]) -> metadata.Distribution:
    info = tmp_path / "example-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("\n".join(["Metadata-Version: 2.4", "Name: example", "Version: 1.0",
                                              *lines]) + "\n")
    return metadata.PathDistribution(info)


@pytest.mark.parametrize(("lines", "agpl"), [
    (["License: Dual Licensed - GNU AFFERO GPL 3.0 or Artifex Commercial License"], True),
    (["License-Expression: AGPL-3.0-or-later"], True),
    (["Classifier: License :: OSI Approved :: GNU Affero General Public License v3"], True),
    (["License-File: licenses/GNU_AFFERO_GPL_3.0.txt"], True),
    (["License-Expression: MPL-2.0"], False),
    (["License: Mozilla Public License 2.0\n        ... the GNU Affero General Public License ..."], False),
    (["Classifier: Topic :: Office/Business :: Affero"], False),
])
def test_the_check_reads_every_place_a_licence_is_declared(tmp_path, lines, agpl):
    assert declares_agpl(_dist(tmp_path, lines)) is agpl
