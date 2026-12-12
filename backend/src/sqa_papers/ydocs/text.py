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
    """Apply non-overlapping ``(start, end, replacement)`` edits (code point offsets of the current text)."""
    current = str(text)
    for start, end, new in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        b_start = byte_offset(current, start)
        if end > start:
            del text[b_start:byte_offset(current, end)]
        if new:
            text.insert(b_start, new)
