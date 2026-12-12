"""Licence rule for what the backend ships (docs/develop/licensing.md): nothing under the AGPL.

``agpl_distributions`` names every installed Python distribution that declares the AGPL in its
licence metadata (``License-Expression``, the first line of ``License``, trove classifiers) or
ships a licence file named after it. A test runs it on the CI environment, the release check on the
built image (with the Docling extra).
"""

from __future__ import annotations

import re
from importlib import metadata

AGPL = re.compile(r"(?<![a-z])AGPL|Affero", re.IGNORECASE)


def declares_agpl(dist: metadata.Distribution) -> bool:
    meta = dist.metadata
    license_head = ((meta.get("License") or "").strip().splitlines() or [""])[0]  # not a pasted text
    declared = [meta.get("License-Expression") or "", license_head,
                *(c for c in meta.get_all("Classifier") or [] if c.startswith("License ::")),
                *(meta.get_all("License-File") or [])]
    return any(AGPL.search(text) for text in declared)


def agpl_distributions() -> list[str]:
    """``name version`` of every installed distribution under the AGPL, sorted."""
    return sorted({f"{d.metadata['Name']} {d.version}" for d in metadata.distributions() if declares_agpl(d)})


if __name__ == "__main__":
    found = agpl_distributions()
    print("AGPL distributions:", ", ".join(found) if found else "none")
    raise SystemExit(1 if found else 0)
