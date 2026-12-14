"""``data``: results and logs an empirical paper rests on (ADR 2 §1–§3, stream S1).

=========  ==========================  ======  ====================================================
format     files                       limit   selectors
=========  ==========================  ======  ====================================================
``csv``    ``.csv``                    50 MB   ``row:3-7``, ``col:f1`` / ``col:2``, ``cell:4:f1``
``tsv``    ``.tsv``, ``.tab``          50 MB   as CSV
``json``   ``.json``                   20 MB   ``key:/rq1/precision`` (RFC 6901), ``key:`` = whole
``log``    ``.log``, ``.txt``, ``.out``  20 MB   ``L10`` / ``L10-L42``
=========  ==========================  ======  ====================================================

No selector cites the whole source. The format is the version's (``meta.format``, else its mime);
tables live in :mod:`.table`, JSON in :mod:`.jsondoc`, logs in :mod:`.logfile`. Nothing is executed or
imported: the bytes are parsed, under the limits of ADR 2 §9 (CSV field ≤ 1 MB, ≤ 2 M rows, JSON depth
≤ 64). Spans are cached per version and selector (versions never change), so evidence lists stay cheap.

Reading (``view``) answers windows: a table's header and up to :data:`MAX_LIMIT` rows, a JSON node
pretty-printed with a window of its children, a log's lines. The checker reads rows as a small table
with row numbers, pointers as pretty JSON, logs with line numbers; the deterministic number check
(:mod:`sqa_papers.sources.number_check`) compares the sentence's numbers with the cited values.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from functools import lru_cache
from typing import Any

from ...access.common import AccessError
from .. import address
from . import Prepared, Resolver, Span, Unit, jsondoc, logfile, register, table

MIMES = {"csv": "text/csv; charset=utf-8", "tsv": "text/tab-separated-values; charset=utf-8",
         "json": "application/json", "log": "text/plain; charset=utf-8"}
FORMATS = {"csv": "csv", "tsv": "tsv", "tab": "tsv", "json": "json", "log": "log", "txt": "log", "out": "log"}
LIMITS = {"csv": 50 * 1024 * 1024, "tsv": 50 * 1024 * 1024, "json": 20 * 1024 * 1024,
          "log": logfile.MAX_BYTES}
SELECTORS = {"csv": "rows", "tsv": "rows", "json": "pointer", "log": "lines"}
HINTS = {"rows": "rows (row:3-7), columns (col:f1) or cells (cell:4:f1)", "pointer": "a JSON pointer "
         "(key:/rq1/precision)", "lines": "lines (L10-L42)"}
DEFAULT_LIMIT = {"rows": 100, "pointer": 200, "lines": 500}
MAX_LIMIT = 5000


def format_of_name(name: str) -> str:
    base = (name or "").rsplit("/", 1)[-1].lower()
    fmt = FORMATS.get(base.rsplit(".", 1)[-1] if "." in base else "")
    if fmt is None:
        raise AccessError(f"{name!r}: data sources are CSV/TSV, JSON or logs (.log, .txt, .out)",
                          "unsupported", 422)
    return fmt


def format_of(version) -> str:
    fmt = (version.meta or {}).get("format")
    if fmt in MIMES:
        return fmt
    mime = (version.mime or "").split(";")[0].strip()
    found = [f for f, m in MIMES.items() if m.split(";")[0] == mime]
    if not found:
        raise AccessError("the format of this data version is unknown", "invalid", 422)
    return found[0]


def _prepare_meta(data: bytes, fmt: str) -> dict:
    if fmt in ("csv", "tsv"):
        return table.scan(data, fmt).meta(fmt)
    if fmt == "json":
        doc = jsondoc.parse(data)
        size = len(doc) if isinstance(doc, (dict, list)) else None
        return {"format": "json", "type": jsondoc.kind_of(doc), "size": size}
    return logfile.scan(data)


@lru_cache(maxsize=256)
def _table_span(sha256: str, fmt: str, selector: str) -> Span:
    parsed = address.parse_selector(selector)
    shp = table.shape(sha256, fmt)
    sel = table.select(shp, parsed)
    text, digest = table.span_parts(sha256, fmt, sel)
    return Span(selector, text, table.locator(shp, sel), digest, table.label(sel, shp))


@lru_cache(maxsize=256)
def _json_span(sha256: str, path: str) -> Span:
    node = jsondoc.lookup(jsondoc.document(sha256), path)
    text, _cut = jsondoc.pretty(node)
    selector = f"key:{path}" if path else ""
    return Span(selector, text, {"kind": "pointer", "path": path}, jsondoc.digest(node),
                f"key:{path}" if path else "whole document")


class DataResolver(Resolver):
    kind = "data"
    selectors = ("lines", "rows", "pointer")
    max_bytes = max(LIMITS.values())
    extensions = tuple(f".{ext}" for ext in FORMATS)

    def __init__(self) -> None:
        self.log = logfile.LogLines()

    def prepare(self, data: bytes, name: str) -> Prepared:
        fmt = format_of_name(name)
        if len(data) > LIMITS[fmt]:
            raise AccessError(f"{name or 'the file'} is larger than {LIMITS[fmt] // 2**20} MB "
                              f"(the limit for {fmt.upper()} data)", "too_large", 413)
        return Prepared(mime=MIMES[fmt], format=fmt, meta=_prepare_meta(data, fmt))

    def parse(self, fmt: str, selector: str) -> dict:
        """The parsed selector, checked against the format (422 names what the format takes)."""
        parsed = self.check_selector(selector)
        if parsed["kind"] not in ("whole", SELECTORS[fmt]):
            raise AccessError(f"a {fmt.upper()} source is cited by {HINTS[SELECTORS[fmt]]}, not "
                              f"{selector!r}", "invalid", 422)
        return parsed

    def resolve(self, version, selector: str) -> Span:
        fmt = format_of(version)
        parsed = self.parse(fmt, selector)
        if fmt == "log":
            return self.log.resolve(version, selector)
        if fmt == "json":
            return _json_span(version.sha256, parsed.get("path", ""))
        return _table_span(version.sha256, fmt, selector)

    def follow(self, old, new, selector: str) -> str | None:
        return self.follow_in({}, old, new, selector)

    def follow_in(self, source: dict, old, new, selector: str) -> str | None:
        fmt, new_fmt = format_of(old), format_of(new)
        parsed = self.parse(fmt, selector)
        if parsed["kind"] == "whole":
            return ""
        if fmt != new_fmt:
            return None
        if fmt == "log":
            return self.log.follow(old, new, selector)
        if fmt == "json":
            try:
                jsondoc.lookup(jsondoc.document(new.sha256), parsed["path"])
            except AccessError:
                return None
            return selector
        key = tuple(((source or {}).get("settings") or {}).get("row_key") or ())
        return _follow_table(old.sha256, new.sha256, fmt, parsed, key)

    def judge_text(self, span: Span) -> str:
        kind = span.locator.get("kind")
        if kind == "rows":
            return _numbered_rows(span)
        if kind == "pointer":
            return f"JSON at {span.locator.get('path') or '/'}:\n{span.text}"
        return self.log.judge_text(span)

    def pieces(self, span: Span) -> list[dict]:
        kind = span.locator.get("kind")
        if kind == "lines":
            return self.log.pieces(span)
        rows = span.text.split("\n") if span.text else []
        if kind != "rows" or not rows:
            return [{"no": n, "text": t} for n, t in enumerate(rows, 1)]
        start = span.locator.get("start", 1)
        return [{"no": 0, "text": rows[0]}, *({"no": n, "text": t} for n, t in enumerate(rows[1:], start))]

    def search_units(self, version) -> Iterator[Unit]:
        """Logs by line (``L<n>``), tables by data row (``row:<n>``, the cells joined by `` | ``), JSON by
        scalar value (``key:<pointer>``, the text ``<pointer>: <value>``, so a key's name is found too)."""
        fmt = format_of(version)
        if fmt == "log":
            return self.log.search_units(version)
        if fmt == "json":
            return _json_units(jsondoc.document(version.sha256), "")
        rows = table.data_rows(version.sha256, fmt)
        return (Unit(f"row:{no}", "row", " | ".join(cells)) for no, cells in rows)

    def view(self, version, span: Span, offset: int = 0, limit: int | None = None) -> dict:
        fmt = format_of(version)
        unit = SELECTORS[fmt]
        offset, limit = max(0, int(offset or 0)), min(MAX_LIMIT, max(1, int(limit or DEFAULT_LIMIT[unit])))
        if fmt == "log":
            return self.log.window(version, span, offset, limit)
        if fmt == "json":
            return _json_view(version, span, offset, limit)
        return _table_view(version, span, fmt, offset, limit)


def _json_units(node: Any, path: str) -> Iterator[Unit]:
    """Every scalar of a JSON document in document order (depth ≤ 64, checked on upload)."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _json_units(value, f"{path}/{jsondoc.escape(str(key))}")
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _json_units(value, f"{path}/{i}")
    else:
        value = node if isinstance(node, str) else json.dumps(node)
        yield Unit(f"key:{path}" if path else "", "value", f"{path or '/'}: {value}")


def _numbered_rows(span: Span) -> str:
    """Rows for the judge: the header, then each row with its number (``row | a | b``)."""
    lines = span.text.split("\n") if span.text else []
    if not lines:
        return ""
    start = span.locator.get("start", 1)
    out = [f"{'row':>5} | {lines[0]}"]
    out += [f"{start + n:>5} | {line}" if not line.startswith("… (") else line
            for n, line in enumerate(lines[1:])]
    return "\n".join(out)


def _follow_table(old_sha: str, new_sha: str, fmt: str, parsed: dict, key: tuple[str, ...]) -> str | None:
    old, new = table.shape(old_sha, fmt), table.shape(new_sha, fmt)
    cols = []
    for ref in parsed.get("cols") or []:
        mapped = table.map_column(old, new, ref)
        if mapped is None:
            return None
        cols.append(mapped)
    if "start" not in parsed:
        return f"col:{cols[0]}"
    a = table.map_row(old_sha, new_sha, fmt, parsed["start"], key)
    b = table.map_row(old_sha, new_sha, fmt, parsed["end"], key) if parsed["end"] != parsed["start"] else a
    if a is None or b is None or b < a:
        return None
    if cols:
        return f"cell:{a}:{cols[0]}"
    return f"row:{a}" if a == b else f"row:{a}-{b}"


def _table_view(version, span: Span, fmt: str, offset: int, limit: int) -> dict:
    shp = table.shape(version.sha256, fmt)
    loc = span.locator
    cols = tuple(c - 1 for c in loc["cols"]) if loc.get("cols") else None
    sel = table.Selection(loc["start"], loc["end"], cols)
    data = table.window(version.sha256, fmt, sel, offset, limit)
    head = sel.pick(shp.header)
    pieces = [{"no": 0, "text": " | ".join(head)}]
    pieces += [{"no": r["no"], "text": " | ".join(sel.pick(r["cells"]))} for r in data["rows"]]
    return {"text": "\n".join(p["text"] for p in pieces), "pieces": pieces, "data": data}


def _json_view(version, span: Span, offset: int, limit: int) -> dict:
    path = span.locator.get("path", "")
    node = jsondoc.lookup(jsondoc.document(version.sha256), path)
    text, cut = jsondoc.pretty(node)
    data = {"type": "json", "path": path, "value_type": jsondoc.kind_of(node), "text_truncated": cut,
            **jsondoc.children(node, path, offset, limit)}
    pieces = [{"no": n, "text": t} for n, t in enumerate(text.split("\n"), 1)]
    return {"text": text, "pieces": pieces, "data": data}


register(DataResolver())
