"""Line-addressed text (code, logs, notes): ``L<a>[-L<b>]`` selectors, a line diff for following.

Normalisation for the span hash: line endings unified, trailing whitespace dropped, a final newline
ignored, so re-saving a file with other line endings changes no cited span. Following a new version
maps lines through a line diff (``difflib.SequenceMatcher``, no junk heuristics): unchanged lines map,
and so do lines rewritten in place (a replaced block of the same length maps line by line, so editing
the number on a cited line is a change, not a loss). A range follows when both of its ends map; what
lies between may have changed (its hash then differs and the claim shows ``changed``). Deleted lines
do not map.
"""

from __future__ import annotations

from collections.abc import Iterator
from difflib import SequenceMatcher
from functools import lru_cache

from ...access.common import AccessError
from . import Prepared, Resolver, Span, Unit, sha


def lines_of(text: str) -> tuple[str, ...]:
    """The normalised lines of a text (see the module doc)."""
    rows = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if rows and rows[-1] == "":
        rows.pop()
    return tuple(r.rstrip() for r in rows)


def decode_text(data: bytes, what: str, max_bytes: int) -> str:
    """UTF-8 text of at most ``max_bytes`` without NUL bytes (a BOM is dropped), else 422/413."""
    if len(data) > max_bytes:
        raise AccessError(f"{what} is larger than {max_bytes // 1024} kB", "too_large", 413)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AccessError(f"{what} is not UTF-8 text", "invalid", 422) from exc
    if "\x00" in text:
        raise AccessError(f"{what} is binary (NUL bytes), not text", "invalid", 422)
    return text


@lru_cache(maxsize=16)
def lines_of_version(sha256: str) -> tuple[str, ...]:
    """The normalised lines of a version's text (cached by hash; versions never change)."""
    from ..model import text_of

    return lines_of(text_of(sha256))


@lru_cache(maxsize=16)
def _line_map(old_sha: str, new_sha: str) -> dict[int, int]:
    """:func:`line_map` of two versions (cached per version pair: versions are immutable, so the bytes
    behind two hashes never change)."""
    return line_map(lines_of_version(old_sha), lines_of_version(new_sha))


def line_map(old: tuple[str, ...], new: tuple[str, ...]) -> dict[int, int]:
    """1-based old line → new line for every line inside a matching block."""
    out: dict[int, int] = {}
    for op, i1, i2, j1, j2 in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == "equal" or (op == "replace" and i2 - i1 == j2 - j1):
            out.update({i1 + k + 1: j1 + k + 1 for k in range(i2 - i1)})
    return out


class LinesResolver(Resolver):
    selectors = ("lines",)

    def prepare_text(self, data: bytes, name: str, mime: str, fmt: str) -> tuple[str, Prepared]:
        text = decode_text(data, name or self.kind, self.max_bytes)
        return text, Prepared(mime=mime, format=fmt, meta={"lines": len(lines_of(text))})

    def lines(self, version) -> tuple[str, ...]:
        return lines_of_version(version.sha256)

    def pieces(self, span: Span) -> list[dict]:
        """The span as numbered lines ``{no, text}`` (what capped excerpts count and cut)."""
        start = span.locator.get("start") if span.locator.get("kind") == "lines" else \
            (span.locator.get("lines") or [1])[0]
        rows = span.text.split("\n") if span.text else []
        return [{"no": n, "text": t} for n, t in enumerate(rows, start or 1)]

    def span(self, version, start: int, end: int, locator: dict | None = None) -> Span:
        rows = self.lines(version)
        if start < 1 or end > len(rows):
            raise AccessError(f"L{start}-L{end} is outside the source ({len(rows)} lines)", "invalid", 422)
        text = "\n".join(rows[start - 1:end])
        sel = f"L{start}" if start == end else f"L{start}-L{end}"
        return Span(sel, text, locator or {"kind": "lines", "start": start, "end": end}, sha(text), sel)

    def whole(self, version) -> Span:
        rows = self.lines(version)
        text = "\n".join(rows)
        return Span("", text, {"kind": "lines", "start": 1, "end": len(rows)}, sha(text),
                    f"L1-L{len(rows)}" if rows else "empty")

    def resolve(self, version, selector: str) -> Span:
        parsed = self.check_selector(selector)
        if parsed["kind"] == "whole":
            return self.whole(version)
        return self.span(version, parsed["start"], parsed["end"])

    def map_lines(self, old, new) -> dict[int, int]:
        return _line_map(old.sha256, new.sha256)

    def follow(self, old, new, selector: str) -> str | None:
        parsed = self.check_selector(selector)
        if parsed["kind"] == "whole":
            return ""
        mapping = self.map_lines(old, new)
        a, b = mapping.get(parsed["start"]), mapping.get(parsed["end"])
        if a is None or b is None or b < a:
            return None
        return f"L{a}" if a == b else f"L{a}-L{b}"

    def search_units(self, version) -> Iterator[Unit]:
        for no, line in enumerate(self.lines(version), 1):
            yield Unit(f"L{no}", "line", line)

    def judge_text(self, span: Span) -> str:
        """Numbered lines, so the judge (and a person) can say which line holds what."""
        return "\n".join(f"{p['no']:>5}| {p['text']}" for p in self.pieces(span))
