"""Licence rule for what becomes part of our programs (docs/develop/licensing.md): the tool is
Apache-2.0, so nothing under the GPL or AGPL may be linked into it. LGPL (psycopg) and MPL (spylls)
allow dynamic use and stay. Separate programs and data in the images (TeX Live, Ghostscript, git)
are not linked and are not checked here.

``copyleft_distributions`` names every installed Python distribution that declares the GPL or AGPL
in its licence metadata (``License-Expression``, the first line of ``License``, ``License ::``
classifiers, licence file names); ``copyleft_npm_packages`` every non-dev package of the frontend's
``package-lock.json`` whose licence is in the GPL family, LGPL included (minified into one bundle,
even the LGPL's terms are hard to meet). An SPDX choice (``EPL-2.0 OR GPL-2.0 WITH
Classpath-exception-2.0``, sprotty) passes when one alternative is outside that family: we take that
one. A test runs both in CI, the release check the Python one on the built image (with the Docling
extra).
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


def _split_top(expr: str, op: str) -> list[str]:
    """``expr`` split at ``op`` (`` OR ``/`` AND ``) outside parentheses."""
    parts, depth, start, i = [], 0, 0, 0
    while i < len(expr):
        depth += {"(": 1, ")": -1}.get(expr[i], 0)
        if depth == 0 and expr.startswith(op, i):
            parts.append(expr[start:i])
            start = i = i + len(op)
            continue
        i += 1
    return [*parts, expr[start:]]


def _enclosed(expr: str) -> bool:
    """Whether one pair of parentheses encloses all of ``expr``."""
    depth = 0
    for i, ch in enumerate(expr):
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if depth == 0 and i < len(expr) - 1:
            return False
    return expr.startswith("(") and depth == 0


def gpl_family_licence(expr: str) -> bool:
    """Whether an npm licence (an SPDX expression) binds us to the GPL family: every alternative of
    an ``OR`` does, or one part of an ``AND``."""
    expr = expr.strip()
    while _enclosed(expr):
        expr = expr[1:-1].strip()
    if len(alternatives := _split_top(expr, " OR ")) > 1:
        return all(gpl_family_licence(a) for a in alternatives)
    if len(parts := _split_top(expr, " AND ")) > 1:
        return any(gpl_family_licence(p) for p in parts)
    return bool(GPL_FAMILY.search(expr))


def copyleft_npm_packages(lock_path: Path) -> list[str]:
    """Non-dev packages of an npm lock file whose licence is in the GPL family, sorted."""
    packages = json.loads(lock_path.read_text())["packages"]
    return sorted(f"{path.removeprefix('node_modules/')} {info.get('license')}"
                  for path, info in packages.items()
                  if path and not info.get("dev") and gpl_family_licence(str(info.get("license") or "")))


if __name__ == "__main__":
    found = copyleft_distributions()
    print("GPL/AGPL distributions:", ", ".join(found) if found else "none")
    raise SystemExit(1 if found else 0)
