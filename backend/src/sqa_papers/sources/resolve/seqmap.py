"""Map positions of an old sequence onto a new one (rows of a table, lines of a log) for following.

Like the line diff of code (``lines.py``): equal stretches map, and replaced stretches of equal length
map item by item, so an item edited in place maps (its content changed) instead of getting lost. Large
inputs stay cheap: the common prefix and suffix are matched first (data files mostly grow at the end or
change locally), and only a middle part of at most :data:`MAX_DIFF` items each is diffed with
``difflib``. A larger middle is aligned greedily: equal runs map (compared in chunks at C speed); at a
difference the nearer of "items inserted" (the old item found within :data:`WINDOW` ahead in the new
sequence) and "items deleted" (the other way round) resynchronises, and an item found in neither maps
one to one (edited in place). After :data:`MAX_STEPS` differences the rest stays unmapped (lost).
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from difflib import SequenceMatcher

MAX_DIFF = 100_000
WINDOW = 10_000
MAX_STEPS = 5_000
_CHUNK = 1024

Blocks = tuple[tuple[int, int, int], ...]  # (old start, length, new start), 0-based, sorted by old start


def _common_prefix(a: Sequence, b: Sequence) -> int:
    n = min(len(a), len(b))
    i = 0
    while i < n and a[i] == b[i]:
        i += 1
    return i


def _common_suffix(a: Sequence, b: Sequence, prefix: int) -> int:
    n = min(len(a), len(b)) - prefix
    i = 0
    while i < n and a[len(a) - 1 - i] == b[len(b) - 1 - i]:
        i += 1
    return i


def _run(a: Sequence, b: Sequence, i: int, j: int) -> int:
    """How many items from ``a[i]`` and ``b[j]`` on are equal."""
    n = 0
    while i + n + _CHUNK <= len(a) and j + n + _CHUNK <= len(b) and \
            a[i + n:i + n + _CHUNK] == b[j + n:j + n + _CHUNK]:
        n += _CHUNK
    while i + n < len(a) and j + n < len(b) and a[i + n] == b[j + n]:
        n += 1
    return n


def _find(seq: Sequence, value, start: int) -> int | None:
    try:
        return seq.index(value, start, start + WINDOW)
    except ValueError:
        return None


def _greedy(a: Sequence, b: Sequence, offset: int) -> list[tuple[int, int, int]]:
    out, i, j, steps = [], 0, 0, 0
    while i < len(a) and j < len(b) and steps <= MAX_STEPS:
        if n := _run(a, b, i, j):
            out.append((offset + i, n, offset + j))
            i, j = i + n, j + n
            continue
        steps += 1
        inserted, deleted = _find(b, a[i], j), _find(a, b[j], i)
        if inserted is not None and (deleted is None or inserted - j <= deleted - i):
            j = inserted
        elif deleted is not None:
            i = deleted
        else:
            out.append((offset + i, 1, offset + j))
            i, j = i + 1, j + 1
    return out


def _middle(a: Sequence, b: Sequence, offset: int) -> list[tuple[int, int, int]]:
    if len(a) > MAX_DIFF or len(b) > MAX_DIFF:
        return _greedy(a, b, offset)
    out = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            out.append((offset + i1, i2 - i1, offset + j1))
    return out


def blocks(a: Sequence, b: Sequence) -> Blocks:
    """The mapping blocks from ``a`` to ``b`` (see the module doc)."""
    prefix = _common_prefix(a, b)
    suffix = _common_suffix(a, b, prefix)
    out = [(0, prefix, 0)] if prefix else []
    old_mid, new_mid = a[prefix:len(a) - suffix], b[prefix:len(b) - suffix]
    out += _middle(old_mid, new_mid, prefix) if len(old_mid) and len(new_mid) else []
    if suffix:
        out.append((len(a) - suffix, suffix, len(b) - suffix))
    return tuple(out)


def position(mapping: Blocks, index: int) -> int | None:
    """The new 0-based index of old ``index``, or None when it does not map."""
    starts = [blk[0] for blk in mapping]
    at = bisect_right(starts, index) - 1
    if at < 0:
        return None
    start, length, new = mapping[at]
    return new + index - start if index < start + length else None
