"""SyncTeX lookups on the server, for agents that cannot click into the PDF: source line → PDF
position (forward) and PDF position → source line (inverse).

A Python port of the browser's ``frontend/src/lib/synctex`` (itself from LaTeX Workshop / synctex-js,
MIT): only the positioned records (``x``, ``g``, ``k``, ``$``, ``r`` …) are indexed, each with the
height of the box around it; coordinates are PDF points, top-left origin.
"""

from __future__ import annotations

import gzip
import math
import re
from dataclasses import dataclass, field

UNIT = 65781.76  # scaled points per PDF point
_INPUT = re.compile(r"Input:([0-9]+):(.+)")
_OFFSET = re.compile(r"(X|Y) Offset:(-?[0-9]+)")
_OPEN_PAGE = re.compile(r"\{([0-9]+)$")
_CLOSE_PAGE = re.compile(r"\}([0-9]+)$")
_BOX = re.compile(r"[\[(]([0-9]+),([0-9]+):(-?[0-9]+),(-?[0-9]+):(-?[0-9]+),(-?[0-9]+),(-?[0-9]+)")
_ELEMENT = re.compile(r"(.)([0-9]+),([0-9]+):(-?[0-9]+),(-?[0-9]+)(:?(-?[0-9]+))?")


@dataclass
class Record:
    kind: str
    page: int
    left: float
    bottom: float
    height: float
    width: float | None


@dataclass
class SyncTex:
    offset: tuple[float, float] = (0.0, 0.0)
    inputs: dict[str, str] = field(default_factory=dict)       # number → path as written
    lines: dict[str, dict[int, list[Record]]] = field(default_factory=dict)  # path → line → records


class _Parser:
    def __init__(self) -> None:
        self.out, self.page, self.heights = SyncTex(), None, []

    def line(self, text: str) -> None:
        if m := _INPUT.match(text):
            self.out.inputs[m.group(1)] = m.group(2)
        elif m := _OFFSET.match(text):
            x, y = self.out.offset
            value = int(m.group(2)) / UNIT
            self.out.offset = (value, y) if m.group(1) == "X" else (x, value)
        elif m := _OPEN_PAGE.match(text):
            self.page, self.heights = int(m.group(1)), []
        elif (m := _CLOSE_PAGE.match(text)) and self.page is not None:
            self.page = None
        elif m := _BOX.match(text):
            self.heights.append(int(m.group(6)) / UNIT)
        elif text in ("]", ")"):
            if len(self.heights) > 1:
                self.heights.pop()
        elif (m := _ELEMENT.match(text)) and self.page is not None and self.heights:
            self.element(m)

    def element(self, m: re.Match) -> None:
        path = self.out.inputs.get(m.group(2))
        if path is None:
            return
        width = int(m.group(7)) / UNIT if m.group(7) else None
        rec = Record(m.group(1), self.page, int(m.group(4)) / UNIT, int(m.group(5)) / UNIT,
                     self.heights[-1], width)
        self.out.lines.setdefault(path, {}).setdefault(int(m.group(3)), []).append(rec)


def parse(data: bytes) -> SyncTex:
    """Parse ``output.synctex.gz`` (gzip or plain bytes)."""
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    parser = _Parser()
    for text in data.decode("utf-8", errors="replace").split("\n")[1:]:
        parser.line(text)
    return parser.out


def normalise(path: str) -> str:
    path = re.sub(r"/{2,}", "/", path.replace("\\", "/").replace("/./", "/"))
    return path[2:] if path.startswith("./") else path


def _input_for(sync: SyncTex, path: str) -> str | None:
    want = normalise(path)
    names = list(sync.lines)
    return next((n for n in names if normalise(n) == want), None) or next(
        (n for n in names if normalise(n).endswith("/" + want)), None)


def _positioned(records: list[Record]) -> list[Record]:
    return [r for r in records if r.kind not in ("k", "r")]


def _rect(records: list[Record]) -> tuple[float, float, float, float]:
    """``(top, bottom, left, right)`` around the records."""
    recs = _positioned(records) or records
    top = min(r.bottom - r.height for r in recs)
    bottom = max(r.bottom for r in recs)
    left = min(r.left for r in recs)
    right = max((r.left + r.width for r in recs if r.width is not None), default=left)
    return top, bottom, left, right


def _first_page(by_line: dict[int, list[Record]], line: int) -> list[Record]:
    records = by_line.get(line) or []
    page = min((r.page for r in records), default=None)
    return [r for r in records if r.page == page]


def forward(sync: SyncTex, path: str, line: int) -> dict | None:
    """``{page, x, y, rect: [x0, y0, x1, y1]}`` for a source line (interpolated between lines)."""
    name = _input_for(sync, path)
    if name is None:
        return None
    by_line = sync.lines[name]
    lines = sorted(by_line)
    i = next((k for k, no in enumerate(lines) if no >= line), len(lines) - 1)
    recs = _first_page(by_line, lines[i])
    if not recs:
        return None
    ox, oy = sync.offset
    top, bottom, left, right = _rect(recs)
    height = max(bottom - top, 8.0)
    if i > 0 and lines[i] > line:
        prev_bottom = _rect(_first_page(by_line, lines[i - 1]))[1]
        if prev_bottom < bottom:
            l0, l1 = lines[i - 1], lines[i]
            bottom = (prev_bottom * (l1 - line) + bottom * (line - l0)) / (l1 - l0)
    right = right if right > left else left + 200
    return {"page": recs[0].page, "x": round(left + ox, 2), "y": round(bottom + oy, 2),
            "rect": [round(v, 2) for v in (left + ox, bottom - height + oy, right + ox, bottom + oy)]}


def _contains(outer: tuple, inner: tuple) -> bool:
    return outer[2] <= inner[2] and outer[3] >= inner[3] and outer[1] >= inner[1] and outer[0] <= inner[0]


def inverse(sync: SyncTex, page: int, x: float, y: float) -> dict | None:
    """``{path, line}`` of the source under a point (PDF points from the page's top-left)."""
    x0, y0 = x - sync.offset[0], y - sync.offset[1]
    best: tuple | None = None
    best_rect, best_dist = (0.0, 2e16, 0.0, 2e16), 2e16
    for name, by_line in sync.lines.items():
        for no, records in by_line.items():
            for r in _positioned([rec for rec in records if rec.page == page]):
                rect = (r.bottom - r.height, r.bottom, r.left, r.left + r.width if r.width else r.left)
                dist = math.hypot((rect[2] + rect[3]) / 2 - x0, (rect[0] + rect[1]) / 2 - y0)
                if _contains(best_rect, rect) or (dist < best_dist and not _contains(rect, best_rect)):
                    best, best_rect, best_dist = (name, no), rect, dist
    return {"path": normalise(best[0]), "line": best[1]} if best else None
