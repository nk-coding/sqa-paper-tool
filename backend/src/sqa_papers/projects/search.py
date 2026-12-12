"""Project-wide search and replace over the text files (the editor's search panel).

Semantics follow the in-editor find (CodeMirror ``@codemirror/search``): plain text is literal;
regex mode is multi-line (``^``/``$`` per line), and its replacement knows ``$&``, ``$1``…,
``$$`` and ``\\n``/``\\r``/``\\t``/``\\\\``; "whole word" means a match neither starts nor ends
inside a word. Patterns run in the ``regex`` module with a time limit per file, so a
catastrophic pattern fails fast (422 ``pattern_too_slow``) instead of tying up a worker; the
query length, the number of listed matches and the total time are capped.

Offsets in results are UTF-16 code units (what the browser's editor counts), lines are 1-based.
Replacements are applied per file as minimal edits through ``ydocs.service.apply_edits`` (one
update per file, checked against the text that was matched), so live editors receive them and
anchors on untouched text survive.
"""

from __future__ import annotations

import bisect
import glob
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import lru_cache

import regex

from . import textdocs
from .errors import Conflict, Invalid, ProjectError

MAX_QUERY = 1000
MAX_REPLACEMENT = 10_000
MAX_GLOBS = 500
MAX_RESULTS = 2000
MAX_FILE_CHARS = 4_000_000
FILE_TIMEOUT = 0.5  # seconds one pattern may spend on one file
TOTAL_BUDGET = 8.0  # seconds for a whole search
PREVIEW_BEFORE = 60
PREVIEW_AFTER = 160

_EDGE = r"(?:(?<!\w)|(?!\w))"  # not between two word characters
_ASTRAL = re.compile("[\U00010000-\U0010ffff]")
_UNQUOTE = re.compile(r"\\([nrt\\])")
_DOLLAR = re.compile(r"\$([$&]|\d+)")

Read = Callable[[dict], str]


class PatternTooSlow(ProjectError):
    status, code = 422, "pattern_too_slow"


@dataclass(frozen=True)
class Query:
    q: str
    regex: bool = False
    case: bool = False
    word: bool = False
    include: str = ""
    exclude: str = ""


def compile_query(query: Query) -> regex.Pattern:
    """The query as a ``regex`` pattern (422 ``invalid`` for empty, too long or broken patterns)."""
    if not query.q:
        raise Invalid("the search text is empty")
    if len(query.q) > MAX_QUERY:
        raise Invalid(f"the search text is longer than {MAX_QUERY} characters")
    source = query.q if query.regex else regex.escape(query.q)
    if query.word:
        source = f"{_EDGE}(?:{source}){_EDGE}"
    flags = regex.V0 | regex.MULTILINE | (0 if query.case else regex.IGNORECASE)
    try:
        return regex.compile(source, flags)
    except (regex.error, OverflowError, RecursionError) as exc:
        raise Invalid(f"invalid regular expression: {exc}") from exc


# ---- path filters -------------------------------------------------------------------------------


@lru_cache(maxsize=256)
def _glob_regex(pattern: str) -> re.Pattern:
    """A VS Code-like glob: without a slash it matches a name anywhere; a folder matches its files."""
    pattern = pattern.strip().removeprefix("./").strip("/")
    forms = [pattern, f"{pattern}/**"]
    if "/" not in pattern:
        forms += [f"**/{pattern}", f"**/{pattern}/**"]
    return re.compile("|".join(glob.translate(f, recursive=True, include_hidden=True) for f in forms))


def _globs(spec: str) -> list[re.Pattern]:
    parts = [p.strip() for p in (spec or "").split(",") if p.strip()]
    if len(spec or "") > MAX_GLOBS:
        raise Invalid(f"file filters are longer than {MAX_GLOBS} characters")
    return [_glob_regex(p) for p in parts]


def path_filter(include: str, exclude: str) -> Callable[[str], bool]:
    """Comma-separated include / exclude globs (empty include = every file)."""
    inc, exc = _globs(include), _globs(exclude)

    def keep(path: str) -> bool:
        if inc and not any(g.match(path) for g in inc):
            return False
        return not any(g.match(path) for g in exc)

    return keep


def candidates(rows: Iterable[dict], query: Query) -> list[dict]:
    """The text files a query looks at, by path."""
    keep = path_filter(query.include, query.exclude)
    return sorted((r for r in rows if r["kind"] == "text" and keep(r["path"])), key=lambda r: r["path"])


# ---- matching -----------------------------------------------------------------------------------


class _Clock:
    def __init__(self, budget: float = TOTAL_BUDGET) -> None:
        self.deadline = time.monotonic() + budget

    def left(self) -> float:
        return self.deadline - time.monotonic()


def find_all(pattern: regex.Pattern, text: str, clock: _Clock) -> list[regex.Match] | None:
    """Non-empty matches of ``pattern`` in ``text``; None when the overall budget ran out.

    A file that alone takes longer than ``FILE_TIMEOUT`` raises ``PatternTooSlow``."""
    left = clock.left()
    if left <= 0:
        return None
    limit = min(FILE_TIMEOUT, left)
    try:
        return [m for m in pattern.finditer(text, timeout=limit) if m.end() > m.start()]
    except TimeoutError:
        if limit < FILE_TIMEOUT:
            return None
        raise PatternTooSlow("the pattern takes too long (catastrophic backtracking?); simplify it") from None


class _Positions:
    """Code point offset → UTF-16 offset and line of one text."""

    def __init__(self, text: str) -> None:
        self.line_starts = [0] + [m.end() for m in re.finditer("\n", text)]
        self.astral = [m.start() for m in _ASTRAL.finditer(text)]

    def utf16(self, offset: int) -> int:
        return offset + bisect.bisect_left(self.astral, offset) if self.astral else offset

    def line(self, offset: int) -> int:
        return bisect.bisect_right(self.line_starts, offset)


def _preview(text: str, pos: _Positions, m: regex.Match) -> dict:
    line = pos.line(m.start())
    line_start = pos.line_starts[line - 1]
    line_end = pos.line_starts[line] - 1 if line < len(pos.line_starts) else len(text)
    shown_end = min(m.end(), line_end)
    return {
        "from": pos.utf16(m.start()), "to": pos.utf16(m.end()), "line": line,
        "before": text[max(line_start, m.start() - PREVIEW_BEFORE):m.start()],
        "cut_before": m.start() - PREVIEW_BEFORE > line_start,
        "match": text[m.start():shown_end],
        "after": text[shown_end:min(line_end, shown_end + PREVIEW_AFTER)],
    }


def search(rows: Iterable[dict], query: Query, read: Read) -> dict:
    """Matches grouped by file: ``{files: [{file_id, path, generated, count, matches}], total,
    file_count, truncated}``. ``count`` is the file's full count, ``matches`` stop at the cap."""
    pattern = compile_query(query)
    clock, out, total, truncated = _Clock(), [], 0, False
    for row in candidates(rows, query):
        if total >= MAX_RESULTS:
            truncated = True
            break
        text = read(row)
        if len(text) > MAX_FILE_CHARS:
            continue
        found = find_all(pattern, text, clock)
        if found is None:
            truncated = True
            break
        if not found:
            continue
        pos, room = _Positions(text), MAX_RESULTS - total
        truncated = truncated or len(found) > room
        out.append({"file_id": str(row["id"]), "path": row["path"], "generated": row["generated"],
                    "count": len(found), "matches": [_preview(text, pos, m) for m in found[:room]]})
        total += min(len(found), room)
    return {"files": out, "total": sum(f["count"] for f in out), "listed": total,
            "file_count": len(out), "truncated": truncated}


# ---- replacing ----------------------------------------------------------------------------------


def expand(query: Query, replacement: str, m: regex.Match) -> str:
    """The replacement for one match (CodeMirror's rules, see the module docstring)."""
    if not query.regex:
        return replacement
    text = _UNQUOTE.sub(lambda u: {"n": "\n", "r": "\r", "t": "\t"}.get(u.group(1), "\\"), replacement)

    def group(d: regex.Match) -> str:
        ref = d.group(1)
        if ref == "&":
            return m.group(0)
        if ref == "$":
            return "$"
        for size in range(len(ref), 0, -1):
            n = int(ref[:size])
            if 0 < n <= len(m.groups()):
                return (m.group(n) or "") + ref[size:]
        return d.group(0)

    return _DOLLAR.sub(group, text)


@dataclass(frozen=True)
class Target:
    """Which matches a replace touches: ``files`` (ids) restricts the files, ``expected`` maps
    file ids to the match counts the user saw, ``match_from`` (UTF-16) picks one match."""

    files: frozenset[str] | None = None
    expected: dict[str, int] | None = None
    match_from: int | None = None


def _check_expected(target: Target, plans: dict[str, list[regex.Match]]) -> None:
    for file_id, count in (target.expected or {}).items():
        if len(plans.get(file_id, ())) != count:
            raise Conflict("the files changed since the search; search again")


def _plan(rows: list[dict], query: Query, target: Target, read: Read) -> tuple[dict, list[str]]:
    """file id → (row, matches) for the writable targets, plus the generated files skipped."""
    pattern, clock = compile_query(query), _Clock()
    plans, found_by_id, skipped = {}, {}, []
    for row in candidates(rows, query):
        fid = str(row["id"])
        if target.files is not None and fid not in target.files:
            continue
        if row["generated"]:
            skipped.append(row["path"])
            continue
        text = read(row)
        found = find_all(pattern, text, clock) if len(text) <= MAX_FILE_CHARS else []
        if found is None:
            raise PatternTooSlow("the replacement ran out of time; narrow the search")
        found_by_id[fid] = found
        if target.match_from is not None:
            pos = _Positions(text)
            found = [m for m in found if pos.utf16(m.start()) == target.match_from]
        if found:
            plans[fid] = (row, found)
    _check_expected(target, found_by_id)
    if target.match_from is not None and len(plans) != 1:
        raise Conflict("that match is gone; search again")
    return plans, skipped


def replace(conn, rows: list[dict], query: Query, replacement: str, actor, target: Target,
            read: Read) -> dict:
    """Replace the matches in every targeted, writable file; all files or none (409 on a change)."""
    if len(replacement) > MAX_REPLACEMENT:
        raise Invalid(f"the replacement is longer than {MAX_REPLACEMENT} characters")
    plans, skipped = _plan(rows, query, target, read)
    files = []
    for fid, (row, found) in plans.items():
        edits = [(m.start(), m.end(), expand(query, replacement, m)) for m in found]
        expect = {m.start(): m.group(0) for m in found}
        try:
            textdocs.service().apply_edits(conn, fid, edits, actor, expect=expect)
        except ValueError as exc:
            raise Conflict("the file changed while replacing; search again") from exc
        files.append({"file_id": fid, "path": row["path"], "count": len(found)})
    return {"files": files, "total": sum(f["count"] for f in files), "skipped": skipped}
