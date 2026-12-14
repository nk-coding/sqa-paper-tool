"""CSV and TSV tables of ``data`` sources: parsing under limits, row spans, row identity for following.

The bytes are never held as one string: every pass streams the version's blob through ``csv.reader``
(``utf-8-sig``; a BOM is dropped). The first row is the header; ``row:<n>`` counts data rows from 1,
the header excluded, and blank lines are no rows. Cells are trimmed. Limits (ADR 2 §9): a field of at
most 1 MB, at most 2 M data rows; the delimiter of a ``.csv`` is sniffed among ``, ; | tab`` from its
first lines (a ``.tsv`` is tab-separated).

Spans hash the *cells* (the selected header names, then every selected row as canonical JSON), so
re-quoting, other line endings or a row that only moved leave ``span_sha256`` equal; the row numbers
are not part of the hash. The span's ``text`` is a small table (header line, then one line per row,
cells joined by `` | ``), cut after :data:`MAX_TEXT` characters with a ``… (n more rows)`` line.

Following a new version (ADR 2 §3): rows map by the source's ``row_key`` columns when they are set
and present in both headers (a key that is missing or repeated in the new version does not map),
otherwise by a row diff over the rows' content (``seqmap``); columns map by header name, also when
cited by number.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from array import array
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import IO

from ... import blobs
from ...access.common import AccessError
from . import seqmap

MAX_FIELD = 1024 * 1024
MAX_ROWS = 2_000_000
MAX_TEXT = 16_000
MAX_META_COLUMNS = 200
SNIFF_LINES = 50
DELIMITERS = ",;\t|"

csv.field_size_limit(MAX_FIELD)  # process-wide; Python's default (128 kB) is lower than the ADR's 1 MB


def _bad(detail: str, code: str = "invalid", status: int = 422) -> AccessError:
    return AccessError(detail, code, status)


def iter_rows(stream: IO[str], delimiter: str) -> Iterator[list[str]]:
    """Trimmed rows (header first), blank lines skipped; the limits raise 413/422."""
    count = 0
    try:
        for row in csv.reader(stream, delimiter=delimiter):
            if not row:
                continue
            count += 1
            if count > MAX_ROWS + 1:
                raise _bad(f"the table has more than {MAX_ROWS:,} rows", "too_large", 413)
            yield [cell.strip() for cell in row]
    except csv.Error as exc:
        if "field larger" in str(exc):
            raise _bad("a field of the table is larger than 1 MB", "too_large", 413) from exc
        raise _bad(f"the table cannot be read as CSV: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise _bad("the table is not UTF-8 text") from exc


def sniff(head: str, fmt: str) -> str:
    """The delimiter: tab for TSV, else sniffed from the first lines (``,`` when unsure)."""
    if fmt == "tsv":
        return "\t"
    sample = "\n".join(head.splitlines()[:SNIFF_LINES])
    try:
        return csv.Sniffer().sniff(sample, delimiters=DELIMITERS).delimiter
    except csv.Error:
        return ","


def _text(stream: IO[bytes]) -> IO[str]:
    return io.TextIOWrapper(stream, encoding="utf-8-sig", newline="")


@dataclass(frozen=True)
class Shape:
    delimiter: str
    header: tuple[str, ...]
    rows: int

    def meta(self, fmt: str) -> dict:
        return {"format": fmt, "delimiter": self.delimiter, "header": list(self.header[:MAX_META_COLUMNS]),
                "columns": len(self.header), "rows": self.rows}


def scan(data: bytes, fmt: str) -> Shape:
    """Check new bytes (UTF-8, no NUL, the limits) and describe them."""
    if b"\x00" in data:
        raise _bad("the table is binary (NUL bytes), not text")
    delimiter = sniff(data[:64 * 1024].decode("utf-8", "ignore"), fmt)
    rows = iter_rows(_text(io.BytesIO(data)), delimiter)
    header = tuple(next(rows, []))
    return Shape(delimiter, header, sum(1 for _ in rows))


def _open(sha256: str) -> IO[str]:
    return _text(blobs.path_for(sha256).open("rb"))


@lru_cache(maxsize=32)
def shape(sha256: str, fmt: str) -> Shape:
    """The shape of a stored version (cached by hash: versions never change)."""
    with blobs.path_for(sha256).open("rb") as fh:
        delimiter = sniff(fh.read(64 * 1024).decode("utf-8", "ignore"), fmt)
    with _open(sha256) as stream:
        rows = iter_rows(stream, delimiter)
        header = tuple(next(rows, []))
        return Shape(delimiter, header, sum(1 for _ in rows))


def data_rows(sha256: str, fmt: str, start: int = 1, end: int | None = None) -> Iterator[tuple[int, list]]:
    """``(row number, cells)`` of data rows ``start..end`` (1-based, inclusive), streamed."""
    with _open(sha256) as stream:
        rows = iter_rows(stream, shape(sha256, fmt).delimiter)
        next(rows, None)
        for no, cells in enumerate(rows, 1):
            if end is not None and no > end:
                return
            if no >= start:
                yield no, cells


# ── selections ────────────────────────────────────────────────────────────────────────────


def column(header: tuple[str, ...], ref: str | int) -> int:
    """The 0-based index of a column cited by 1-based number or by name (exact, else the one
    case-insensitive match). A number beyond the columns is read as a name (``col:2021``)."""
    if isinstance(ref, int):
        if 1 <= ref <= len(header):
            return ref - 1
        ref = str(ref)
    if ref in header:
        return header.index(ref)
    lowered = [h.lower() for h in header]
    if lowered.count(ref.lower()) == 1:
        return lowered.index(ref.lower())
    shown = ", ".join(header[:20]) + (" …" if len(header) > 20 else "")
    raise _bad(f"the table has no column {ref!r} (columns: {shown or 'none'})")


@dataclass(frozen=True)
class Selection:
    start: int
    end: int
    cols: tuple[int, ...] | None  # 0-based; None = every column
    whole: bool = False

    def pick(self, cells: list[str] | tuple[str, ...]) -> list[str]:
        if self.cols is None:
            out = list(cells)
            while out and out[-1] == "":
                out.pop()
            return out
        return [cells[i] if i < len(cells) else "" for i in self.cols]


def select(shp: Shape, parsed: dict) -> Selection:
    """The rows and columns a parsed selector (``whole`` or ``rows``) names; 422 outside the table."""
    cols = tuple(column(shp.header, c) for c in parsed["cols"]) if parsed.get("cols") else None
    if "start" not in parsed:
        return Selection(1, shp.rows, cols, whole=parsed["kind"] == "whole")
    if parsed["end"] > shp.rows:
        raise _bad(f"row {parsed['end']} is outside the table ({shp.rows} data rows)")
    return Selection(parsed["start"], parsed["end"], cols)


def locator(shp: Shape, sel: Selection) -> dict:
    out = {"kind": "rows", "start": sel.start, "end": sel.end}
    if sel.cols is not None:
        out.update(cols=[i + 1 for i in sel.cols], names=[shp.header[i] for i in sel.cols])
    return out


def label(sel: Selection, shp: Shape) -> str:
    rows = f"row {sel.start}" if sel.start == sel.end else f"rows {sel.start}-{sel.end}"
    if sel.whole:
        return f"rows 1-{shp.rows}" if shp.rows else "header only"
    if sel.cols is None:
        return rows
    names = ", ".join(shp.header[i] or str(i + 1) for i in sel.cols)
    return f"column {names}" if sel.start == 1 and sel.end == shp.rows else f"{rows}, column {names}"


def _line(cells: list[str]) -> str:
    return " | ".join(c.replace("\r", " ").replace("\n", " ") for c in cells)


def _feed(digest, cells: list[str]) -> None:
    digest.update(json.dumps(cells, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")


def span_parts(sha256: str, fmt: str, sel: Selection) -> tuple[str, str]:
    """``(text, span_sha256)`` of a selection (see the module doc)."""
    shp = shape(sha256, fmt)
    digest = hashlib.sha256()
    head = sel.pick(shp.header)
    _feed(digest, head)
    lines, size, dropped = [_line(head)], 0, 0
    for _no, cells in data_rows(sha256, fmt, sel.start, sel.end):
        picked = sel.pick(cells)
        _feed(digest, picked)
        if size <= MAX_TEXT:
            lines.append(_line(picked))
            size += len(lines[-1]) + 1
        else:
            dropped += 1
    if dropped:
        lines.append(f"… ({dropped} more rows)")
    return "\n".join(lines), digest.hexdigest()


def window(sha256: str, fmt: str, sel: Selection, offset: int, limit: int) -> dict:
    """Rows ``offset..offset+limit`` of a selection (all cells; the selection's columns in ``cols``)."""
    shp = shape(sha256, fmt)
    first = sel.start + offset
    last = min(sel.end, first + limit - 1)
    rows = [{"no": no, "cells": cells} for no, cells in data_rows(sha256, fmt, first, last)] \
        if first <= last else []
    return {"type": "table", "format": fmt, "delimiter": shp.delimiter, "header": list(shp.header),
            "columns": len(shp.header), "rows_total": shp.rows,
            "selection": {"start": sel.start, "end": sel.end,
                          "cols": [i + 1 for i in sel.cols] if sel.cols is not None else None},
            "offset": offset, "limit": limit, "rows": rows, "more": last < sel.end}


# ── following ─────────────────────────────────────────────────────────────────────────────


def _h64(cells) -> int:
    raw = json.dumps(cells, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return int.from_bytes(hashlib.blake2b(raw, digest_size=8).digest(), "big", signed=True)


@lru_cache(maxsize=4)
def row_hashes(sha256: str, fmt: str, key: tuple[str, ...] = ()) -> array | None:
    """One 64-bit hash per data row: of its cells, or of its ``key`` columns (None: a key column is
    missing from the header)."""
    header = shape(sha256, fmt).header
    try:
        cols = Selection(1, 1, tuple(column(header, k) for k in key)) if key else Selection(1, 1, None)
    except AccessError:
        return None
    return array("q", (_h64(cols.pick(cells)) for _no, cells in data_rows(sha256, fmt)))


@lru_cache(maxsize=8)
def _blocks(old_sha: str, new_sha: str, fmt: str) -> seqmap.Blocks:
    return seqmap.blocks(row_hashes(old_sha, fmt), row_hashes(new_sha, fmt))


def map_row(old_sha: str, new_sha: str, fmt: str, row: int, key: tuple[str, ...]) -> int | None:
    """The new number of data row ``row`` (see the module doc), or None."""
    old_keys = row_hashes(old_sha, fmt, key) if key else None
    new_keys = row_hashes(new_sha, fmt, key) if key else None
    if old_keys is not None and new_keys is not None:
        wanted = old_keys[row - 1]
        return new_keys.index(wanted) + 1 if new_keys.count(wanted) == 1 else None
    found = seqmap.position(_blocks(old_sha, new_sha, fmt), row - 1)
    return None if found is None else found + 1


def map_column(old: Shape, new: Shape, ref: str | int) -> str | int | None:
    """The same column (by header name) in the new version, spelled as cited; None when it is gone."""
    try:
        name = old.header[column(old.header, ref)]
    except AccessError:
        return None
    if name not in new.header:
        return None
    return new.header.index(name) + 1 if isinstance(ref, int) and ref <= len(old.header) else ref


def check_key(sha256: str, fmt: str, key: tuple[str, ...]) -> None:
    """A row key must name columns of the table whose values identify every row (422 otherwise)."""
    hashes = row_hashes(sha256, fmt, key)
    if hashes is None:
        header = shape(sha256, fmt).header
        for k in key:
            column(header, k)  # raises naming the missing column
    repeated = len(hashes) - len(set(hashes))
    if repeated:
        raise _bad(f"the row key {', '.join(key)} repeats in {repeated} rows; choose columns that identify "
                   "every row")
