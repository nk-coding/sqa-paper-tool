"""``note``: Markdown up to 200 kB written in the tool (a meeting decision, a design rationale).

Cited by lines (``L3-L5``) or paragraphs (``p:2``; blocks separated by blank lines). Notes are
project text that only people can vouch for: the checker never sends them to the judge
(``judged = False``) and answers ``cannot_judge`` "notes are verified by people".
"""

from __future__ import annotations

from ...access.common import AccessError
from . import Prepared, Span, register
from .lines import LinesResolver, lines_of


def paragraphs(rows: tuple[str, ...]) -> list[tuple[int, int]]:
    """1-based (first line, last line) of each block of non-blank lines."""
    out: list[tuple[int, int]] = []
    start = None
    for n, line in enumerate(rows, 1):
        if line.strip() and start is None:
            start = n
        elif not line.strip() and start is not None:
            out.append((start, n - 1))
            start = None
    if start is not None:
        out.append((start, len(rows)))
    return out


class NoteResolver(LinesResolver):
    kind = "note"
    selectors = ("lines", "passage")
    judged = False
    max_bytes = 200 * 1024

    def prepare(self, data: bytes, name: str) -> Prepared:
        text, prepared = self.prepare_text(data, name, "text/markdown; charset=utf-8", "markdown")
        paras = paragraphs(lines_of(text))
        layer = [{"key": f"p:{i}", "start": a, "end": b} for i, (a, b) in enumerate(paras, 1)]
        return Prepared(prepared.mime, prepared.format, {**prepared.meta, "paragraphs": len(paras)}, layer)

    def resolve(self, version, selector: str) -> Span:
        parsed = self.check_selector(selector)
        if parsed["kind"] != "passage":
            return super().resolve(version, selector)
        if parsed["unit"] != "p":
            raise AccessError("a note is cited by lines (L3-L5) or paragraphs (p:2)", "invalid", 422)
        paras = paragraphs(self.lines(version))
        a, b = parsed["start"], parsed["end"]
        if b > len(paras):
            raise AccessError(f"p:{b} is outside the note ({len(paras)} paragraphs)", "invalid", 422)
        first, last = paras[a - 1][0], paras[b - 1][1]
        locator = {"kind": "passage", "unit": "p", "start": a, "end": b, "lines": [first, last]}
        span = self.span(version, first, last, locator)
        sel = f"p:{a}" if a == b else f"p:{a}-{b}"
        return Span(sel, span.text, locator, span.span_sha256, sel)

    def follow(self, old, new, selector: str) -> str | None:
        parsed = self.check_selector(selector)
        if parsed["kind"] != "passage":
            return super().follow(old, new, selector)
        old_paras, new_paras = paragraphs(self.lines(old)), paragraphs(self.lines(new))
        if parsed["end"] > len(old_paras):
            return None
        mapping = self.map_lines(old, new)
        first = mapping.get(old_paras[parsed["start"] - 1][0])
        last = mapping.get(old_paras[parsed["end"] - 1][1])
        starts = {p[0]: i for i, p in enumerate(new_paras, 1)}
        ends = {p[1]: i for i, p in enumerate(new_paras, 1)}
        if first not in starts or last not in ends or ends[last] < starts[first]:
            return None
        a, b = starts[first], ends[last]
        return f"p:{a}" if a == b else f"p:{a}-{b}"


register(NoteResolver())
