"""A test that removes a container it started also removes the container's anonymous volumes.

The compiler image declares ``VOLUME /var/lib/compiler``; ``docker rm -f`` without ``-v`` leaves that
volume behind on every run (up to ~200 MB each), and on the shared dev machine the leftovers filled the
disk until Postgres crashed (2026-12-18). Every ``docker rm`` in the tests therefore passes ``-v``.
"""

from __future__ import annotations

import re
from pathlib import Path

TESTS = Path(__file__).parent
DOCKER_RM = re.compile(r"""\[\s*["']docker["']\s*,\s*["']rm["'](?P<args>[^\]]*)\]""")


def test_every_docker_rm_in_the_tests_removes_the_volumes_too():
    offenders = []
    for path in sorted(TESTS.rglob("*.py")):
        for m in DOCKER_RM.finditer(path.read_text(encoding="utf-8")):
            args = re.findall(r"""["']([^"']+)["']""", m.group("args"))
            if "-v" not in args and "--volumes" not in args:
                offenders.append(f"{path.name}: {m.group(0)}")
    assert not offenders, "docker rm without -v leaves anonymous volumes behind:\n" + "\n".join(offenders)
