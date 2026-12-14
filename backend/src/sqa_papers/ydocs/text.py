"""Y.Doc helpers: one root ``Y.Text`` named ``content`` per text file.

pycrdt indexes ``Text`` in UTF-8 bytes; everything outside this package uses Python string
(code point) offsets. The helpers here convert, so callers never see byte offsets.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from pycrdt import Doc, Text

ROOT = "content"
EMPTY_UPDATE = b"\x00\x00"


def load_doc(state: bytes | None, client_id: int | None = None) -> tuple[Doc, Text]:
    doc = Doc(client_id=client_id) if client_id is not None else Doc()
    text = doc.get(ROOT, type=Text)
    if state:
        doc.apply_update(state)
    return doc, text


def byte_offset(s: str, index: int) -> int:
    return len(s[:index].encode("utf-8"))


def capture(doc: Doc, change: Callable[[], None]) -> bytes | None:
    """Run ``change`` in one transaction; return the resulting update (None if nothing changed)."""
    updates: list[bytes] = []
    sub = doc.observe(lambda event: updates.append(event.update))
    try:
        with doc.transaction():
            change()
    finally:
        doc.unobserve(sub)
    return updates[0] if updates else None


def apply_edits(text: Text, edits: Iterable[tuple[int, int, str]]) -> None:
    """Apply non-overlapping ``(start, end, replacement)`` edits (code point offsets of the current text).

    Each replacement is applied so that anchors keep covering it (docs/develop/anchors.md,
    "Edits at an anchor's edge"): text shared by old and new is not touched, and the new text goes
    right after the first replaced character before the old ones are deleted.
    """
    current = str(text)
    for start, end, new in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        start, end, new = trim_replacement(current, start, end, new)
        split = replacement_split(current, start, end, new)
        b_start, b_split, b_end = (byte_offset(current, i) for i in (start, split, end))
        if new:
            text.insert(b_split, new)
        grown = len(new.encode("utf-8"))
        if b_end > b_split:
            del text[b_split + grown:b_end + grown]
        if b_split > b_start:
            del text[b_start:b_split]


def trim_replacement(current: str, start: int, end: int, new: str) -> tuple[int, int, str]:
    """The edit without the characters the old and the new text share at their ends."""
    old = current[start:end]
    head = 0
    while head < min(len(old), len(new)) and old[head] == new[head]:
        head += 1
    tail = 0
    while tail < min(len(old), len(new)) - head and old[-1 - tail] == new[-1 - tail]:
        tail += 1
    return start + head, end - tail, new[head:len(new) - tail]


def replacement_split(current: str, start: int, end: int, new: str) -> int:
    """Where the new text of a (trimmed) replacement goes, ``start`` or ``start + 1``.

    Anchors stick to their first and last character. After the first replaced character the new
    text lies after a start that stuck to it and before an end that stuck to the last one, so a
    span whose edge was replaced keeps covering the replacement. One replaced character cannot
    serve both edges: it keeps the start when the word goes on after it (``w`` → ``W`` in ``we``),
    else the end (``2`` → ``3`` in ``70.2``).
    """
    if not new or end == start:
        return start
    if end - start >= 2 or (end < len(current) and current[end].isalnum()):
        return start + 1
    return start
