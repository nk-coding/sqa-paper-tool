"""Logs of ``data`` sources (``.log``, ``.txt``, ``.out`` ≤ 20 MB): line-addressed like code, but read
as a stream and cut for reading.

The lines are normalised like code (``lines.lines_of``: line endings unified, trailing whitespace
dropped) while streaming the blob, so a 20 MB log never becomes one string. A span hashes all its
lines; its ``text`` stops after :data:`MAX_TEXT` characters with a ``… (n more lines)`` line. Following
maps lines through ``seqmap`` (prefix and suffix first, so an appended log is cheap).
"""

from __future__ import annotations

import hashlib
import io
from functools import lru_cache

from ... import blobs
from ...access.common import AccessError
from . import Span, seqmap
from .lines import LinesResolver

MAX_BYTES = 20 * 1024 * 1024
MAX_TEXT = 16_000


def scan(data: bytes) -> dict:
    """Check new bytes (UTF-8 text without NUL) and count their lines, streaming."""
    if b"\x00" in data:
        raise AccessError("the log is binary (NUL bytes), not text", "invalid", 422)
    try:
        with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig") as stream:
            count = sum(1 for _ in stream)
    except UnicodeDecodeError as exc:
        raise AccessError("the log is not UTF-8 text", "invalid", 422) from exc
    return {"format": "log", "lines": count}


@lru_cache(maxsize=4)
def log_lines(sha256: str) -> tuple[str, ...]:
    with io.TextIOWrapper(blobs.path_for(sha256).open("rb"), encoding="utf-8-sig", errors="replace") as fh:
        return tuple(line.rstrip() for line in fh)


@lru_cache(maxsize=8)
def _blocks(old_sha: str, new_sha: str) -> seqmap.Blocks:
    return seqmap.blocks(log_lines(old_sha), log_lines(new_sha))


def joined(rows: tuple[str, ...]) -> tuple[str, str]:
    """``(text cut after MAX_TEXT, sha256 of all lines joined by newlines)``."""
    digest, kept, size = hashlib.sha256(), [], 0
    for n, row in enumerate(rows):
        digest.update((("\n" if n else "") + row).encode("utf-8"))
        if size <= MAX_TEXT:
            kept.append(row)
            size += len(row) + 1
    if len(kept) < len(rows):
        kept.append(f"… ({len(rows) - len(kept)} more lines)")
    return "\n".join(kept), digest.hexdigest()


class LogLines(LinesResolver):
    """The log part of the data resolver (not registered by itself)."""

    kind = "data"
    max_bytes = MAX_BYTES

    def lines(self, version) -> tuple[str, ...]:
        return log_lines(version.sha256)

    def span(self, version, start: int, end: int, locator: dict | None = None) -> Span:
        rows = self.lines(version)
        if start < 1 or end > len(rows):
            raise AccessError(f"L{start}-L{end} is outside the log ({len(rows)} lines)", "invalid", 422)
        text, sha = joined(rows[start - 1:end])
        sel = f"L{start}" if start == end else f"L{start}-L{end}"
        return Span(sel, text, locator or {"kind": "lines", "start": start, "end": end}, sha, sel)

    def whole(self, version) -> Span:
        rows = self.lines(version)
        text, sha = joined(rows)
        return Span("", text, {"kind": "lines", "start": 1, "end": len(rows)}, sha,
                    f"L1-L{len(rows)}" if rows else "empty")

    def follow(self, old, new, selector: str) -> str | None:
        parsed = self.check_selector(selector)
        if parsed["kind"] == "whole":
            return ""
        mapping = _blocks(old.sha256, new.sha256)
        a, b = seqmap.position(mapping, parsed["start"] - 1), seqmap.position(mapping, parsed["end"] - 1)
        if a is None or b is None or b < a:
            return None
        return f"L{a + 1}" if a == b else f"L{a + 1}-L{b + 1}"

    def window(self, version, span: Span, offset: int, limit: int) -> dict:
        loc = span.locator
        rows = self.lines(version)
        first = loc["start"] + offset
        last = min(loc["end"], first + limit - 1)
        pieces = [{"no": n, "text": rows[n - 1]} for n in range(first, last + 1)]
        data = {"type": "lines", "start": loc["start"], "end": loc["end"], "lines_total": len(rows),
                "offset": offset, "limit": limit, "more": last < loc["end"]}
        return {"text": "\n".join(p["text"] for p in pieces), "pieces": pieces, "data": data}
