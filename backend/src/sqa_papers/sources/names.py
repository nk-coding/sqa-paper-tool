"""What a source is called: a short ``name`` (the file name, extension last) and a ``detail`` (where it is
from), shown behind it in brackets: ``AppConfig.kt`` + ``mdeo-cloud@e581935/platform/backend/config``.

The name decides the kind, the format and the syntax highlighting, so its extension has to end it. Whoever
uploads may still send both in one string, the detail in brackets at the end; :func:`split` takes them
apart. The same rule splits the names stored before the two were separate (data step of migration 042,
and archives exported before it).
"""

from __future__ import annotations

import re

MAX_DETAIL = 300
# "/" cannot stand in an uploaded file name; agents wrote U+2215 (division slash) for it.
SLASH = "\N{DIVISION SLASH}"
_SLASHES = re.compile(rf"\s*{SLASH}\s*")
_BEFORE_EXTENSION = re.compile(rf"(\S.*?)\s*\(([^()]*{SLASH}[^()]*)\)(\.[A-Za-z0-9]{{1,10}})")


def clean_detail(detail: str | None) -> str:
    """One line, real slashes, at most :data:`MAX_DETAIL` characters."""
    return " ".join(_SLASHES.sub("/", detail or "").split())[:MAX_DETAIL].strip()


def _closing_bracket(text: str) -> int:
    """Where the bracket pair that ends ``text`` opens, or -1."""
    depth = 0
    for i in range(len(text) - 1, -1, -1):
        depth += {")": 1, "(": -1}.get(text[i], 0)
        if depth == 0:
            return i if text[i] == "(" else -1
    return -1


def split(name: str | None) -> tuple[str, str]:
    """``(name, detail)``: ``eval.py (repo/code)`` → ``eval.py`` and ``repo/code``. Brackets inside a name
    stay (``plot (1).png``), unless they hold a path (``survey (thesis ∕ data).csv`` → ``survey.csv``)."""
    text = (name or "").strip()
    at = _closing_bracket(text)
    if at > 0 and text[at - 1].isspace() and (detail := clean_detail(text[at + 1:-1])):
        return text[:at].strip(), detail
    if found := _BEFORE_EXTENSION.fullmatch(text):
        return found[1] + found[3], clean_detail(found[2])
    return text, ""


def full(name: str | None, detail: str | None) -> str:
    """Both in one string, for places that show plain text: ``eval.py (repo/code)``."""
    return f"{name or ''} ({detail})" if detail else name or ""
