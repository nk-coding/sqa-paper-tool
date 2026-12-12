"""Position markers for the shadow ("position") build of a snapshot of the sources.

``instrument`` copies the sources and inserts ``\\sqaPOS{<n>}`` at safe points (``texscan``) of the
main file's body and of every ``.tex`` file the body ``\\input``s/``\\include``s:

- **item markers** at the start and end of every anchored passage (comment thread, claim,
  suggestion), keyed by the anchor id;
- **sentence markers** at the start and end of the text of every source line (``edge``) and at the
  sentence boundaries inside lines (``writing.latex.boundaries``), keyed by ``(path, line, col,
  side)`` of the requested point in the snapshot (``col`` in UTF-16 code units, like the editor).

A requested point moves over markup only (``\\textcolor{black}{``, closing braces), never over
printed text; an item boundary inside a word moves to the word's edge first. A point without a safe
spot gets no marker (the browser falls back to word matching there). ``PRELUDE`` (one line,
prepended to the main file, so no line number changes) defines the macros: ``\\sqaPOS`` (a start point, always
before a character that starts a paragraph in vertical mode anyway, so it may ``\\leavevmode``) and
``\\sqaPOE`` (an end point: only in horizontal mode, never starting a paragraph) add a
``\\pdfsavepos`` and a ``\\write`` whatsit (zero width, no text); the write, expanded at shipout,
records ``<n> <page> <x sp> <y sp> <baselineskip>`` in ``output.sqapos``. The primitives come from
expl3's engine-neutral names, so pdfLaTeX, XeLaTeX and LuaLaTeX behave the same.
"""

from __future__ import annotations

import bisect
import posixpath
import re
from dataclasses import dataclass, field

from ..writing import latex
from . import texscan

PRELUDE = (
    r"\newwrite\sqaPOSout\immediate\openout\sqaPOSout=\jobname.sqapos\relax"
    r"\expandafter\let\expandafter\sqaPOSsave\csname tex_savepos:D\endcsname"
    r"\expandafter\let\expandafter\sqaPOSx\csname tex_lastxpos:D\endcsname"
    r"\expandafter\let\expandafter\sqaPOSy\csname tex_lastypos:D\endcsname"
    r"\protected\def\sqaPOSmark#1{\sqaPOSsave\edef\sqaPOSw{\noexpand\write\sqaPOSout"
    r"{#1 \noexpand\the\ReadonlyShipoutCounter\space\noexpand\the\sqaPOSx\space\noexpand\the\sqaPOSy"
    r"\space\the\dimexpr\baselineskip\relax}}\sqaPOSw}"
    r"\protected\def\sqaPOS#1{\ifvmode\leavevmode\fi\sqaPOSmark{#1}}"
    r"\protected\def\sqaPOE#1{\ifhmode\sqaPOSmark{#1}\fi}"
)
SNAP = 160          # characters a requested point may move over markup
WORD_EDGE = 40      # characters an item boundary inside a word may move to the word's edge
_PUNCT = ".,;:!?)'\""
_INCLUDE = re.compile(r"\\(?:input|include|subfile)\s*\{([^{}\n]+)\}")


@dataclass
class Instrumented:
    sources: dict[str, bytes]
    roles: dict[int, list[tuple]] = field(default_factory=dict)  # marker → ("item", id, side) | sentence
    requested: int = 0     # points asked for
    placed: int = 0        # markers inserted (points sharing a spot share a marker)


def _target(name: str, texts: dict[str, str]) -> str | None:
    name = posixpath.normpath(name.strip())
    for candidate in (name, f"{name}.tex"):
        if candidate in texts:
            return candidate
    return None


def body_files(texts: dict[str, str], main: str) -> dict[str, tuple[int, int]]:
    """``{path: (start, end)}``: the main file's body and every ``.tex`` file it includes from there."""
    body = texscan.body_range(texts.get(main, ""))
    if body is None:
        return {}
    out: dict[str, tuple[int, int]] = {main: body}
    todo = [main]
    while todo:
        path = todo.pop()
        start, end = out[path]
        masked = latex.mask_comments(texts[path])
        for m in _INCLUDE.finditer(masked, start, end):
            child = _target(m.group(1), texts)
            if child is not None and child not in out and child.endswith(".tex"):
                out[child] = (0, len(texts[child]))
                todo.append(child)
    return out


def snap_start(points: texscan.Points, text: str, q: int) -> int | None:
    """The safe start point at or after ``q`` with only markup in between."""
    for j in range(q, min(q + SNAP, len(text) + 1)):
        if j in points.starts:
            return j
        if j < len(text) and points.visible[j]:
            return None
    return None


def snap_end(points: texscan.Points, text: str, q: int) -> int | None:
    """The safe end point at ``q``, before it over markup, or after it over markup and at most three
    punctuation characters (an end before ", which" covers the comma)."""
    for j in range(q, max(q - SNAP, -1), -1):
        if j in points.ends:
            return j
        if j > 0 and points.visible[j - 1]:
            break
    punct = 0
    for j in range(q + 1, min(q + SNAP, len(text)) + 1):
        if points.visible[j - 1]:
            if text[j - 1] not in _PUNCT or punct == 3:
                return None
            punct += 1
        if j in points.ends:
            return j
    return None


def _word_edges(text: str, start: int, end: int) -> tuple[int, int]:
    """An item boundary inside a word moves to that word's edge (outward)."""
    lo = max(0, start - WORD_EDGE)
    while start > lo and start < len(text) and text[start - 1].isalnum() and text[start].isalnum():
        start -= 1
    hi = min(len(text), end + WORD_EDGE)
    while 0 < end < hi and text[end - 1].isalnum() and text[end].isalnum():
        end += 1
    return start, end


def _code_line(line: str) -> str:
    """A source line without its comment."""
    m = re.search(r"(?<!\\)(?:\\\\)*%", line)
    return line[:m.end() - 1] if m else line


def line_requests(text: str, start: int, end: int) -> list[tuple[int, str, bool]]:
    """``(offset, side, edge)``: the first and last printed-looking character of every line's code."""
    out: list[tuple[int, str, bool]] = []
    pos = 0
    for line in text.split("\n"):
        code = _code_line(line)
        stripped = code.strip()
        if stripped and pos >= start and pos + len(line) <= end:
            lead = len(code) - len(code.lstrip())
            out.append((pos + lead, "start", True))
            out.append((pos + len(code.rstrip()), "end", True))
        pos += len(line) + 1
    return out


def sentence_requests(text: str, start: int, end: int) -> list[tuple[int, str, bool]]:
    """``(offset, side, edge)`` of the sentence boundaries inside ``[start, end)``."""
    out: list[tuple[int, str, bool]] = []
    for prev, nxt in latex.boundaries(text, latex.find_cites(text)):
        if start < prev < end:
            out.append((prev, "end", False))
        if start <= nxt < end:
            out.append((nxt, "start", False))
    return out


class _Planner:
    """Requested points → markers (one per spot), with the roles each marker plays."""

    def __init__(self, texts: dict[str, str], files: dict[str, tuple[int, int]], user: texscan.UserMacros,
                 max_markers: int):
        self.texts, self.files, self.max = texts, files, max_markers
        self.points = {p: texscan.scan(texts[p], s, e, user) for p, (s, e) in files.items()}
        self.spots: dict[tuple[str, int], int] = {}
        self.ends: set[int] = set()   # markers at end points (they never start a paragraph)
        self.roles: dict[int, list[tuple]] = {}
        self.requested = 0
        self._line_starts = {p: [0, *(m.end() for m in re.finditer("\n", texts[p]))] for p in files}

    def place(self, path: str, offset: int | None, role: tuple, side: str) -> None:
        self.requested += 1
        if offset is None:
            return
        spot = (path, offset)
        if spot not in self.spots:
            if len(self.spots) >= self.max:
                return
            self.spots[spot] = len(self.spots) + 1
            if side == "end":
                self.ends.add(self.spots[spot])
        self.roles.setdefault(self.spots[spot], []).append(role)

    def line_col(self, path: str, offset: int) -> tuple[int, int]:
        """1-based line and 0-based UTF-16 column of ``offset`` (what the browser's editor counts)."""
        starts = self._line_starts[path]
        line = bisect.bisect_right(starts, offset)
        head = self.texts[path][starts[line - 1]:offset]
        return line, len(head.encode("utf-16-le")) // 2

    def item(self, anchor: dict) -> None:
        path, text = anchor["path"], self.texts[anchor["path"]]
        if anchor.get("quote") is not None and text[anchor["start"]:anchor["end"]] != anchor["quote"]:
            return  # resolved against another text than this snapshot
        start, end = _word_edges(text, anchor["start"], anchor["end"])
        while end > start and text[end - 1].isspace():
            end -= 1
        if end <= start:
            return
        pts = self.points[path]
        self.place(path, snap_start(pts, text, start), ("item", anchor["id"], "start"), "start")
        self.place(path, snap_end(pts, text, end), ("item", anchor["id"], "end"), "end")

    def sentences(self, path: str) -> None:
        text, (start, end) = self.texts[path], self.files[path]
        wanted: dict[tuple[int, str], bool] = {}
        for offset, side, edge in line_requests(text, start, end) + sentence_requests(text, start, end):
            wanted[(offset, side)] = wanted.get((offset, side), False) or edge
        pts = self.points[path]
        for (offset, side), edge in sorted(wanted.items()):
            spot = snap_start(pts, text, offset) if side == "start" else snap_end(pts, text, offset)
            self.place(path, spot, ("sentence", path, *self.line_col(path, offset), side, edge), side)

    def sources(self, srcs: dict[str, bytes], main: str) -> dict[str, bytes]:
        by_file: dict[str, list[tuple[int, int]]] = {}
        for (path, offset), n in self.spots.items():
            by_file.setdefault(path, []).append((offset, n))
        out = dict(srcs)
        for path in set(by_file) | {main}:
            text, parts, last = self.texts[path], [], 0
            for offset, n in sorted(by_file.get(path, [])):
                macro = "sqaPOE" if n in self.ends else "sqaPOS"
                parts += [text[last:offset], f"\\{macro}{{{n}}}"]
                last = offset
            parts.append(text[last:])
            body = "".join(parts)
            if path == main:
                bom = "﻿" if body.startswith("﻿") else ""
                body = bom + PRELUDE + body[len(bom):]
            out[path] = body.encode("utf-8")
        return out


def _texts(srcs: dict[str, bytes]) -> dict[str, str]:
    out = {}
    for path, data in srcs.items():
        if path.endswith((".tex", ".sty", ".cls")):
            try:
                out[path] = data.decode("utf-8")
            except UnicodeDecodeError:
                continue
    return out


def instrument(srcs: dict[str, bytes], main: str, anchors: list[dict], max_markers: int) -> Instrumented:
    """The shadow copy of ``srcs``: markers for ``anchors`` (``{id, path, start, end}``, offsets into the
    snapshot's text) first, then the sentence markers, at most ``max_markers`` spots."""
    texts = _texts(srcs)
    files = body_files(texts, main)
    if main not in files:
        return Instrumented(sources=dict(srcs))
    plan = _Planner(texts, files, texscan.user_macros(list(texts.values())), max_markers)
    for anchor in anchors:
        if anchor.get("path") in files and anchor.get("start") is not None and anchor.get("end") is not None:
            plan.item(anchor)
    for path in sorted(files, key=lambda p: (p != main, p)):
        plan.sentences(path)
    return Instrumented(sources=plan.sources(srcs, main), roles=plan.roles, requested=plan.requested,
                        placed=len(plan.spots))


_RECORD = re.compile(r"^(\d+) (\d+) (-?\d+) (-?\d+) (-?[\d.]+)pt$")


def parse_records(data: bytes) -> dict[int, tuple[int, int, int, float]]:
    """``{marker: (page, x sp, y sp, baselineskip pt)}`` from ``output.sqapos``; a marker written more
    than once (its text was typeset twice, e.g. a running head) is dropped."""
    out: dict[int, tuple[int, int, int, float] | None] = {}
    for line in data.decode("ascii", "replace").splitlines():
        m = _RECORD.match(line.strip())
        if not m:
            continue
        n = int(m.group(1))
        out[n] = None if n in out else (int(m.group(2)), int(m.group(3)), int(m.group(4)), float(m.group(5)))
    return {n: rec for n, rec in out.items() if rec is not None}
