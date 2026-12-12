"""Section-aware chunks (~1500 chars) over sentences for keyword and vector search.

A chunk never crosses a section; consecutive chunks share their last sentence so a
statement split across the boundary is still found whole. The first line names the
section so search hits carry context.
"""

from __future__ import annotations

from .model import Chunk, Item

TARGET_CHARS = 1500


def _flush(buf: list[Item], label: str | None, section_key: str | None) -> Chunk:
    body = " ".join(i.text for i in buf)
    pages = [i.page for i in buf if i.page is not None]
    return Chunk(text=f"{label}\n{body}" if label else body, section_key=section_key,
                 page_from=min(pages) if pages else None, page_to=max(pages) if pages else None,
                 item_keys=[i.key for i in buf])


def build_chunks(items: list[Item], target: int = TARGET_CHARS) -> list[Chunk]:
    labels = {i.key: i.label or i.text for i in items if i.kind == "section"}
    chunks: list[Chunk] = []
    buf: list[Item] = []
    size = 0
    current: str | None = None
    for item in items:
        if item.kind not in ("sentence", "caption") or not item.text:
            continue
        if buf and (item.section_key != current or size + len(item.text) > target):
            chunks.append(_flush(buf, labels.get(current or ""), current))
            carry = buf[-1:] if item.section_key == current else []
            buf, size = list(carry), sum(len(i.text) for i in carry)
        current = item.section_key
        buf.append(item)
        size += len(item.text) + 1
    if buf:
        chunks.append(_flush(buf, labels.get(current or ""), current))
    return chunks
