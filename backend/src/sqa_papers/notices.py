"""The open-source licences of the backend's own process, for *Settings → About*: every installed Python
distribution with its version, licence and the licence texts it ships. Read from the installed metadata,
so the list is what this image runs, not what a file in the repository says. The browser bundle's list is
made by its build (``frontend/build/licenses.ts``); the rule on which licences are allowed is
:mod:`sqa_papers.licenses`.
"""

from __future__ import annotations

import re
from functools import lru_cache
from importlib import metadata

OWN = "sqa-papers"
_TEXT_NAMES = re.compile(r"(licen[cs]e|copying|notice|authors)[^/]*$", re.IGNORECASE)
_NOT_TEXT = re.compile(r"\.(py|pyc|pyi|so|json|js)$", re.IGNORECASE)
_HOME = ("homepage", "home", "source", "source code", "repository", "github")


def _licence(meta: metadata.PackageMetadata) -> str:
    """The SPDX expression, else a short ``License`` field, else the licence classifiers."""
    if expression := (meta.get("License-Expression") or "").strip():
        return expression
    field = (meta.get("License") or "").strip()
    classifiers = [c.rsplit(" :: ", 1)[-1] for c in meta.get_all("Classifier") or []
                   if c.startswith("License ::") and not c.endswith("OSI Approved")]
    if field and "\n" not in field and len(field) <= 80:
        return field
    return ", ".join(classifiers)


def _homepage(meta: metadata.PackageMetadata) -> str | None:
    urls = {}
    for entry in meta.get_all("Project-URL") or []:
        label, _, url = entry.partition(",")
        urls[label.strip().lower()] = url.strip()
    found = next((urls[k] for k in _HOME if k in urls), None) or meta.get("Home-page")
    return found if found and found.startswith(("https://", "http://")) else None


@lru_cache(maxsize=1)
def _distributions() -> dict[str, metadata.Distribution]:
    found = {d.metadata["Name"]: d for d in metadata.distributions() if d.metadata["Name"]}
    found.pop(OWN, None)
    return dict(sorted(found.items(), key=lambda kv: kv[0].lower()))


@lru_cache(maxsize=1)
def packages() -> list[dict]:
    """``{name, version, license, homepage}`` of every distribution but our own, by name."""
    return [{"name": name, "version": d.version, "license": _licence(d.metadata) or _first_line(name),
             "homepage": _homepage(d.metadata)} for name, d in _distributions().items()]


def _first_line(name: str) -> str:
    """What a package without licence metadata calls its licence: the title of its text ("MIT License")."""
    head = (text(name) or "").split("\n", 1)[0].strip()
    return head if len(head) <= 80 else ""


def text(name: str) -> str | None:
    """The licence and notice files a distribution ships, one after the other; "" when it ships none, None
    when it is not installed. Only files its own metadata lists are read, never a path from outside."""
    dist = _distributions().get(name)
    if dist is None:
        return None
    files = [f for f in dist.files or []
             if (_TEXT_NAMES.search(str(f)) or ".dist-info/licenses/" in str(f))
             and not _NOT_TEXT.search(str(f))]
    parts = []
    for f in files:
        try:
            parts.append(f.locate().read_text(encoding="utf-8", errors="replace").strip())
        except OSError:
            continue
    field = (dist.metadata.get("License") or "").strip()
    return "\n\n\n".join(dict.fromkeys(p for p in parts if p)) or (field if "\n" in field else "")
