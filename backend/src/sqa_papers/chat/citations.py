"""Parsing and rewriting of ``[Quelle N]`` / ``[Source N]`` citation markers.

Accepted forms (one bracket): ``[Quelle 3]``, ``[Source 3]``, ``[Quellen 1, 3]``,
``[Quelle 1-3]``, ``[Quelle 1–3, 7]``, ``[Quelle 16, Quelle 39]``. The frontend mirrors this regex
in ``src/lib/citations.ts``.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable

_WORD = r"(?:Quellen?|Sources?)"
_ITEM = r"\d+(?:\s*[-–]\s*\d+)?"
CITE_RE = re.compile(rf"\[\s*({_WORD})\s+({_ITEM}(?:\s*[,;]\s*(?:{_WORD}\s+)?{_ITEM})*)\s*\]", re.IGNORECASE)
_CITE_WS_RE = re.compile(r"(?<![ \t])([ \t]*)" + CITE_RE.pattern)  # from a run's start only: linear
_NUM = re.compile(r"(\d+)\s*[-–]\s*(\d+)|(\d+)")
MAX_RANGE = 200


def expand_body(body: str) -> list[int]:
    """Numbers named by a bracket body (``"1, 3-4"`` → ``[1, 3, 4]``), deduplicated, order kept."""
    out: list[int] = []
    seen: set[int] = set()
    for m in _NUM.finditer(body):
        if m.group(3) is not None:
            nums: Iterable[int] = [int(m.group(3))]
        else:
            a, b = int(m.group(1)), int(m.group(2))
            if abs(b - a) > MAX_RANGE:
                nums = [a, b]
            else:
                nums = range(a, b + 1) if a <= b else range(a, b - 1, -1)
        for n in nums:
            if n not in seen:
                seen.add(n)
                out.append(n)
    return out


def cited_numbers(text: str) -> list[int]:
    """All source numbers cited in ``text`` (first occurrence order)."""
    out: list[int] = []
    seen: set[int] = set()
    for m in CITE_RE.finditer(text or ""):
        for n in expand_body(m.group(2)):
            if n not in seen:
                seen.add(n)
                out.append(n)
    return out


def _label(word: str) -> str:
    return "Source" if word.lower().startswith("source") else "Quelle"


def rewrite(text: str, fn: Callable[[int], int | None]) -> str:
    """Rewrite every bracket: each number ``n`` becomes ``fn(n)``; ``None`` drops it, and a bracket
    left without numbers disappears (with one preceding space)."""

    def repl(m: re.Match) -> str:
        new: list[int] = []
        for n in expand_body(m.group(3)):
            mapped = fn(n)
            if mapped is not None and mapped not in new:
                new.append(mapped)
        if not new:
            return ""
        return f"{m.group(1)}[{_label(m.group(2))} {', '.join(str(n) for n in new)}]"

    return _CITE_WS_RE.sub(repl, text or "")


def renumber(text: str, mapping: dict[int, int]) -> str:
    """Apply a ``{old: new}`` mapping (subagent merge); unknown numbers are dropped."""
    return rewrite(text, mapping.get)


def strip_unknown(text: str, known: set[int]) -> str:
    """Drop numbers that are not in ``known`` (hallucinated citations)."""
    return rewrite(text, lambda n: n if n in known else None)
