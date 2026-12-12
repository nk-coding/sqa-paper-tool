"""Licence rule for what becomes part of our programs (docs/develop/licensing.md): the tool is
Apache-2.0, so nothing under the GPL or AGPL may be linked into it. LGPL (psycopg) and MPL (spylls)
allow dynamic use and stay. Separate programs and data in the images (TeX Live, Ghostscript, git)
are not linked and are not checked here.

``copyleft_distributions`` names every installed Python distribution that declares the GPL or AGPL
in its licence metadata (``License-Expression``, the first line of ``License``, ``License ::``
classifiers, licence file names); ``copyleft_npm_packages`` every non-dev package of the frontend's
``package-lock.json`` whose licence is in the GPL family, LGPL included (minified into one bundle,
even the LGPL's terms are hard to meet). A test runs both in CI, the release check the Python one on
the built image (with the Docling extra).
"""

from __future__ import annotations

import json
import re
from importlib import metadata
from pathlib import Path

# GPL or AGPL, not LGPL: "GPL-3.0", "AGPL-3.0", "(GPLv3)", "GNU General Public License", "Affero".
COPYLEFT = re.compile(r"(?<![a-z])A?GPL|Affero|(?<!Lesser )(?<!Library )General Public License",
                      re.IGNORECASE)
GPL_FAMILY = re.compile(r"GPL|General Public License", re.IGNORECASE)


def declares_copyleft(dist: metadata.Distribution) -> bool:
    meta = dist.metadata
    license_head = ((meta.get("License") or "").strip().splitlines() or [""])[0]  # not a pasted text
    declared = [meta.get("License-Expression") or "", license_head,
                *(c for c in meta.get_all("Classifier") or [] if c.startswith("License ::")),
                *(meta.get_all("License-File") or [])]
    return any(COPYLEFT.search(text) for text in declared)


def copyleft_distributions() -> list[str]:
    """``name version`` of every installed distribution under the GPL or AGPL, sorted."""
    return sorted({f"{d.metadata['Name']} {d.version}" for d in metadata.distributions()
                   if declares_copyleft(d)})


def copyleft_npm_packages(lock_path: Path) -> list[str]:
    """Non-dev packages of an npm lock file whose licence is in the GPL family, sorted."""
    packages = json.loads(lock_path.read_text())["packages"]
    return sorted(f"{path.removeprefix('node_modules/')} {info.get('license')}"
                  for path, info in packages.items()
                  if path and not info.get("dev") and GPL_FAMILY.search(str(info.get("license") or "")))


if __name__ == "__main__":
    found = copyleft_distributions()
    print("GPL/AGPL distributions:", ", ".join(found) if found else "none")
    raise SystemExit(1 if found else 0)
