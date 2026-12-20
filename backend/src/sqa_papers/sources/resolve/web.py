"""``web``: a fetched link (HTML, plain text, Markdown, CSV, JSON, code ≤ 10 MB), cited by passages of its
text layer (``sources.extract``): ``p:<n>`` blocks, ``s:<n>`` sentences, ``sec:<n>`` sections.

Plain text and code (format ``text``/``code``, :data:`LINE_FORMATS`) are also cited by lines of the body,
``L<a>-L<b>``, exactly like a code source (decoded with the fetch's charset, the same normalisation and
line diff). A ``code`` version (a code content type, or ``text/plain`` at a URL naming a code file, see
``sources.fetch``) is read by lines: its whole span, the units a search looks at and the viewer are lines;
its passages still resolve, so evidence of an earlier fetch keeps following.

The layer is stored with the version (``text_layer``, the truth); the raw body is only ever served as a
``text/plain`` attachment. Locator: ``{kind: "passage", unit, first, last, start, end, sentences}`` with
``first``/``last`` the unit numbers, ``start``/``end`` code point offsets in the layer's text and
``sentences`` the first and last sentence number inside. The span hash covers the cited text with
whitespace collapsed.

Following a refetch relocates the cited quote in the new text (``ydocs.textquote``, the anchors'
scoring: quote 50, prefix 20, suffix 20, the same thresholds) and maps it onto the new units: found
unchanged → the claim keeps its fingerprint; found with other text (or other unit bounds) → ``changed``;
not found → ``lost``. A section follows its heading.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterator
from functools import lru_cache

from ...access.common import AccessError
from ...ydocs import textquote
from .. import extract
from . import Prepared, Resolver, Span, Unit, code, register, sha
from .lines import LinesResolver, line_map, lines_of

MAX_BYTES = 10 * 1024 * 1024
MIME = {"html": "text/html", "markdown": "text/markdown", "text": "text/plain", "csv": "text/csv",
        "json": "application/json"}
_EXTENSIONS = {"html": "html", "htm": "html", "md": "markdown", "markdown": "markdown", "txt": "text",
               "csv": "csv", "json": "json"}
_CACHE: OrderedDict[str, extract.Layer] = OrderedDict()
_CACHE_SIZE = 32


def _load_units(version_id: str) -> list:
    from ... import db

    with db.connection() as conn:
        row = conn.execute("SELECT text_layer FROM source_versions WHERE id = %s", (version_id,)).fetchone()
    if row is None or row["text_layer"] is None:
        raise FileNotFoundError(f"text layer of source version {version_id}")
    return row["text_layer"]


def layer_of(version) -> extract.Layer:
    """The layer of a version (cached by version id: versions are immutable). Callers that hold only
    the id (evidence rows) get it from the database."""
    key = str(version.id)
    if key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    units = version.text_layer if version.text_layer is not None else _load_units(key)
    layer = _CACHE[key] = extract.Layer(units)
    while len(_CACHE) > _CACHE_SIZE:
        _CACHE.popitem(last=False)
    return layer


def _flat(text: str) -> str:
    return " ".join(text.split())


LINE_FORMATS = ("text", "code")


def by_lines(version) -> bool:
    """Whether a version's body is cited by lines too (plain text, code)."""
    return (version.meta or {}).get("format") in LINE_FORMATS


@lru_cache(maxsize=16)
def _body_lines(sha256: str, charset: str | None) -> tuple[str, ...]:
    from ... import blobs

    return lines_of(extract.decode(blobs.read(sha256), charset).replace("\x00", ""))


class _BodyLines(LinesResolver):
    """``L`` selectors over a plain-text or code version's body (not registered: :class:`WebResolver`
    hands line selectors to it)."""

    kind = "web"

    def lines(self, version) -> tuple[str, ...]:
        return _body_lines(version.sha256, (version.meta or {}).get("charset"))

    def map_lines(self, old, new) -> dict[int, int]:
        return line_map(self.lines(old), self.lines(new))


_LINES = _BodyLines()


class WebResolver(Resolver):
    kind = "web"
    selectors = ("passage", "lines")
    max_bytes = MAX_BYTES

    def _check(self, version, selector: str) -> dict:
        parsed = self.check_selector(selector)
        if parsed["kind"] == "lines" and not by_lines(version):
            fmt = (version.meta or {}).get("format") or "html"
            raise AccessError(f"this version of the link is {fmt}, cited by passages (p:<n>, s:<n>, "
                              "sec:<n>); lines (L10-L42) only for plain text and code", "invalid", 422)
        return parsed

    def prepare(self, data: bytes, name: str) -> Prepared:
        """Bytes without fetch facts (format from the name's extension, else sniffed)."""
        ext = (name or "").rsplit("/", 1)[-1].rsplit(".", 1)[-1].lower() if "." in (name or "") else ""
        fmt = _EXTENSIONS.get(ext) or ("html" if data.lstrip()[:1] == b"<" else "text")
        return self.prepare_body(data, fmt)

    def prepare_body(self, data: bytes, fmt: str, mime: str = "", charset: str | None = None,
                     name: str = "") -> Prepared:
        """The layer and facts of a body; ``name`` (the URL's path) names a code version's language."""
        if len(data) > self.max_bytes:
            raise AccessError("the page is larger than 10 MB", "too_large", 413)
        title, blocks = extract.blocks_of(data, fmt, charset)
        units = extract.build(blocks)
        layer = extract.Layer(units)
        meta = {"format": fmt, "title": title, "blocks": len(units), "sentences": len(layer.sentences),
                "sections": len(layer.sections), "chars": len(layer.text)}
        if fmt == "code":
            meta["language"] = code.language(name)
        return Prepared(mime=f"{mime or MIME.get(fmt, 'text/plain')}; charset=utf-8", format=fmt, meta=meta,
                        text_layer=units)

    def _bounds(self, layer: extract.Layer, parsed: dict) -> tuple[int, int, int, int]:
        """(first unit, last unit, start offset, end offset) of a passage selector."""
        unit = parsed["unit"]
        if unit == "sec":
            if not str(parsed["start"]).isdigit():
                raise AccessError("a web source numbers its sections sec:1, sec:2, …", "invalid", 422)
            a = b = int(parsed["start"])
            count = len(layer.sections)
        else:
            a, b = parsed["start"], parsed["end"]
            count = len(layer.sentences) if unit == "s" else len(layer.blocks)
        if b > count:
            raise AccessError(f"{unit}:{b} is outside the page ({count} of them)", "invalid", 422)
        if unit == "s":
            return a, b, layer.sentences[a - 1][0], layer.sentences[b - 1][1]
        first, last = layer.sections[a - 1] if unit == "sec" else (a, b)
        return a, b, layer.blocks[first - 1]["start"], layer.blocks[last - 1]["end"]

    def resolve(self, version, selector: str) -> Span:
        parsed = self._check(version, selector)
        if parsed["kind"] == "lines":
            return _LINES.span(version, parsed["start"], parsed["end"])
        if parsed["kind"] == "whole" and (version.meta or {}).get("format") == "code":
            return _LINES.whole(version)
        layer = layer_of(version)
        if parsed["kind"] == "whole":
            text = layer.text
            locator = {"kind": "passage", "unit": "whole", "first": 1, "last": len(layer.blocks), "start": 0,
                       "end": len(text), "sentences": [1, len(layer.sentences)]}
            return Span("", text, locator, sha(_flat(text)), "whole page")
        unit = parsed["unit"]
        a, b, start, end = self._bounds(layer, parsed)
        if unit == "s":
            sentences = [a, b]
        else:
            blocks = layer.sections[a - 1] if unit == "sec" else (a, b)
            sentences = list(layer.sentence_range(*blocks))
        sel = f"{unit}:{a}" if a == b else f"{unit}:{a}-{b}"
        text = layer.text[start:end]
        locator = {"kind": "passage", "unit": unit, "first": a, "last": b, "start": start, "end": end,
                   "sentences": sentences}
        return Span(sel, text, locator, sha(_flat(text)), sel)

    def follow(self, old, new, selector: str) -> str | None:
        parsed = self._check(old, selector)
        if parsed["kind"] == "whole":
            return ""
        if parsed["kind"] == "lines":
            return _LINES.follow(old, new, selector) if by_lines(new) else None
        before, after = layer_of(old), layer_of(new)
        unit = parsed["unit"]
        if unit == "sec":
            return self._follow_section(before, after, parsed)
        _a, _b, start, end = self._bounds(before, parsed)
        match = _relocate(before, after, start, end)
        if match is None:
            return None
        spans = ([(s, e) for s, e, _n in after.sentences] if unit == "s"
                 else [(b["start"], b["end"]) for b in after.blocks])
        found = _covered(spans, match.start, match.end)
        if found is None:
            return None
        a, b = found
        return f"{unit}:{a}" if a == b else f"{unit}:{a}-{b}"

    def _follow_section(self, before: extract.Layer, after: extract.Layer, parsed: dict) -> str | None:
        """A section follows its heading: the whole section relocated (else the heading alone) must
        start at a heading of the new page."""
        _a, _b, start, end = self._bounds(before, parsed)
        heading = before.blocks[before.sections[int(parsed["start"]) - 1][0] - 1]
        match = (_relocate(before, after, start, end)
                 or _relocate(before, after, heading["start"], heading["end"]))
        if match is None:
            return None
        block = after.block_at(match.start)
        starts = [first for first, _last in after.sections]
        return f"sec:{starts.index(block) + 1}" if block in starts else None

    def pieces(self, span: Span) -> list[dict]:
        """The span's sentences ``{no, text}`` numbered as on the page (what capped excerpts cut); a line
        span's lines."""
        if span.locator.get("kind") == "lines":
            return _LINES.pieces(span)
        first = (span.locator.get("sentences") or [1])[0] or 1
        parts = [block[s:e] for block in span.text.split(extract.SEP) for s, e in extract.sentence_cuts(block)
                 if block.strip()]
        return [{"no": n, "text": t} for n, t in enumerate(parts, first)]

    def layer_view(self, version) -> dict:
        """The whole layer for the web viewer: blocks with their sentences and the sections; for plain
        text and code also ``line_text``, the body's lines as ``L`` selectors count them."""
        layer = layer_of(version)
        numbers = iter(range(1, len(layer.sentences) + 1))
        blocks = []
        for n, b in enumerate(layer.blocks, 1):
            sentences = [{"no": next(numbers), "start": s, "end": e} for s, e in b["sentences"]]
            blocks.append({"no": n, "key": b["key"], "level": b.get("level") or 0, "start": b["start"],
                           "end": b["end"], "text": b["text"], "sentences": sentences})
        sections = [{"no": i, "first": a, "last": b} for i, (a, b) in enumerate(layer.sections, 1)]
        meta = version.meta or {}
        return {"title": meta.get("title") or "", "format": meta.get("format"),
                "language": meta.get("language"), "blocks": blocks, "sections": sections,
                "line_text": "\n".join(_LINES.lines(version)) if by_lines(version) else None}

    def judge_text(self, span: Span) -> str:
        return _LINES.judge_text(span) if span.locator.get("kind") == "lines" else span.text

    def search_units(self, version) -> Iterator[Unit]:
        """Every sentence ``s:<n>`` of the extracted text; every line ``L<n>`` of a code version."""
        if (version.meta or {}).get("format") == "code":
            yield from _LINES.search_units(version)
            return
        layer = layer_of(version)
        for i, (s, e, _n) in enumerate(layer.sentences, 1):
            yield Unit(f"s:{i}", "sentence", layer.text[s:e])


def _covered(spans: list[tuple[int, int]], start: int, end: int) -> tuple[int, int] | None:
    """1-based first and last unit a relocated match covers: units it overlaps by at least half their
    length (a fuzzy match may run a few characters into a neighbour), else the one it overlaps most."""
    overlaps = [(n, min(e, end) - max(s, start), e - s) for n, (s, e) in enumerate(spans, 1)]
    hits = [n for n, over, size in overlaps if over > 0 and 2 * over >= max(size, 1)]
    if hits:
        return hits[0], hits[-1]
    best = max(overlaps, key=lambda o: o[1], default=None)
    return (best[0], best[0]) if best and best[1] > 0 else None


def _relocate(before: extract.Layer, after: extract.Layer, start: int, end: int):
    quote = before.text[start:end]
    prefix, suffix = textquote.context(before.text, start, end)
    return textquote.search(after.text, quote, prefix, suffix, start)


register(WebResolver())
