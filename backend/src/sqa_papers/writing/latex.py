"""Pure LaTeX helpers: ``\\cite`` sites with their sentences, comment masking, quote location.

Cite commands: every control word containing ``cite`` (natbib ``\\citep``/``\\citet``/
``\\citeauthor``/``\\citealp``…, biblatex ``\\parencite``/``\\textcite``/``\\autocite``/
``\\footcite``/``\\smartcite``/``\\fullcite``…, capitalised and starred forms, ``\\nocite``),
with optional ``[…]`` arguments; biblatex multicites (``\\cites``, ``\\parencites``…) take
several ``{keys}`` groups and ``(…)`` global notes. Comments (``%`` to end of line) are ignored.

A cite's sentence runs from the previous boundary to the next one: a sentence end (``.``/``!``/
``?`` + whitespace, not after an abbreviation such as "e.g." or "et al." or an initial), a blank
line, or a structural command (``\\section``, ``\\item``, ``\\begin``/``\\end``, ``\\caption``…).
Offsets are Python string indices into the file text.
"""

from __future__ import annotations

import bisect
import re
from collections.abc import Callable

_CITE_CMD = re.compile(r"\\([A-Za-z]*[cC]ite[A-Za-z]*)\*?")
_COMMENT = re.compile(r"(?<!\\)%[^\n]*")
_TERMINATOR = re.compile(r"[.!?][\"')\]}]*(?=\s|\\)")
_PARAGRAPH = re.compile(r"\n[ \t]*\n\s*")
_STRUCTURE = re.compile(
    r"\\(?:part|chapter|section|subsection|subsubsection|paragraph|subparagraph|begin|end|label"
    r"|bibliography)\b\*?(?:\[[^\]\n]*\])?(?:\{[^{}\n]*\})?"
    r"|\\(?:item|caption|maketitle|printbibliography)\b\*?(?:\[[^\]\n]*\])?"
)
_ABBREVIATIONS = {
    "e.g", "i.e", "al", "cf", "fig", "figs", "eq", "eqs", "sec", "secs", "tab", "vs", "resp", "approx",
    "no", "ref", "refs", "ch", "chap", "app", "dr", "prof", "mr", "ms", "viz", "ca", "pp", "p", "vol",
}


def mask_comments(text: str) -> str:
    """``text`` with comments replaced by spaces (offsets unchanged)."""
    return _COMMENT.sub(lambda m: " " * len(m.group(0)), text)


def _skip_space(text: str, i: int) -> int:
    while i < len(text) and text[i] in " \t\n" and not text.startswith("\n\n", i):
        i += 1
    return i


def _cite_args(text: str, i: int, multi: bool) -> tuple[int, list[tuple[int, str]]] | None:
    """Parse ``[..](..){keys}`` after a cite command → (end offset, key groups with their offsets)."""
    groups: list[tuple[int, str]] = []
    while True:
        j = _skip_space(text, i)
        if j >= len(text):
            break
        closer = {"[": "]", "(": ")", "{": "}"}.get(text[j])
        if closer is None or (closer == ")" and not multi) or (groups and not multi and closer != "}"):
            break
        end = text.find(closer, j + 1)
        if end < 0:
            break
        if closer == "}":
            groups.append((j + 1, text[j + 1:end]))
            if not multi:
                return end + 1, groups
        i = end + 1
    return (i, groups) if groups else None


def find_cites(text: str) -> list[dict]:
    """Every cite command: ``{cmd, start, end, keys}`` (comments skipped, ``*`` key dropped)."""
    masked = mask_comments(text)
    out = []
    for m in _CITE_CMD.finditer(masked):
        cmd = m.group(1)
        parsed = _cite_args(masked, m.end(), multi=cmd.endswith("cites"))
        if parsed is None:
            continue
        end, groups = parsed
        keys = [k.strip() for _, g in groups for k in g.split(",") if k.strip() and k.strip() != "*"]
        out.append({"cmd": cmd, "start": m.start(), "end": end, "keys": list(dict.fromkeys(keys))})
    return out


def cite_key_spans(text: str, key: str) -> list[tuple[int, int]]:
    """``(start, end)`` of every use of ``key`` inside a cite's key groups (comments skipped)."""
    masked = mask_comments(text)
    spans: list[tuple[int, int]] = []
    for m in _CITE_CMD.finditer(masked):
        parsed = _cite_args(masked, m.end(), multi=m.group(1).endswith("cites"))
        for offset, group in parsed[1] if parsed else []:
            pos = offset
            for part in group.split(","):
                if part.strip() == key:
                    start = pos + len(part) - len(part.lstrip())
                    spans.append((start, start + len(key)))
                pos += len(part) + 1
    return spans


def _is_abbreviation(text: str, dot: int) -> bool:
    if text[dot] != ".":
        return False
    word = re.search(r"([A-Za-z][A-Za-z.]*)$", text[max(0, dot - 12):dot])
    if not word:
        return False
    token = word.group(1).lower()
    return token in _ABBREVIATIONS or (len(token) == 1 and text[dot - 1].isupper())


def boundaries(text: str, cites: list[dict]) -> list[tuple[int, int]]:
    """Sentence boundaries as (end of the previous sentence, start of the next one)."""
    masked = list(mask_comments(text))
    for c in cites:  # "[p. 5]" inside a cite must not end a sentence
        masked[c["start"]:c["end"]] = "\\" + "x" * (c["end"] - c["start"] - 1)
    flat = "".join(masked)
    out = [(0, 0), (len(text), len(text))]
    for m in _TERMINATOR.finditer(flat):
        if not _is_abbreviation(flat, m.start()):
            out.append((m.end(), _skip_space(flat, m.end())))
    out += [(m.start(), m.end()) for m in _PARAGRAPH.finditer(flat)]
    out += [(m.start(), m.end()) for m in _STRUCTURE.finditer(flat)]
    return out


def sentence_around(text: str, start: int, end: int, bounds: list[tuple[int, int]]) -> tuple[int, int]:
    """The sentence containing ``[start, end)``, trimmed of surrounding whitespace."""
    s = max(nxt for prev, nxt in bounds if nxt <= start)
    e = min(prev for prev, nxt in bounds if prev >= end)
    return _trim_sentence(text, s, e)


def sentence_finder(text: str) -> Callable[[int, int], tuple[int, int]]:
    """:func:`sentence_around` for many ranges of one text: boundaries computed and sorted once, each
    lookup a bisection (claim fingerprints cover the enclosing sentence of every claim)."""
    bounds = boundaries(text, find_cites(text))
    starts = sorted(nxt for _prev, nxt in bounds)
    ends = sorted(prev for prev, _nxt in bounds)

    def around(start: int, end: int) -> tuple[int, int]:
        s = starts[bisect.bisect_right(starts, start) - 1]
        e = ends[bisect.bisect_left(ends, end)]
        return _trim_sentence(text, s, e)

    return around


CONTEXT_SENTENCES = 2  # sentences before a claim the checker reads as context (same paragraph only)


def context_finder(text: str) -> Callable[[int, int], dict]:
    """For many ranges of one text: ``{sentence: (start, end), before: (start, end), heading}`` — the
    sentence(s) enclosing the range (as :func:`sentence_finder`, widened to the range), up to
    ``CONTEXT_SENTENCES`` sentences before it within its paragraph (a blank line or a structural
    command such as ``\\section`` ends a paragraph) and the title of the last heading before it in this
    file. The checker reads them as context: what "it" or "this method" refers to, which field is meant."""
    from .outline import headings_in

    bounds = boundaries(text, find_cites(text))
    starts = sorted(nxt for _prev, nxt in bounds)
    ends = sorted(prev for prev, _nxt in bounds)
    flat = mask_comments(text)
    breaks = sorted(m.end() for m in (*_PARAGRAPH.finditer(flat), *_STRUCTURE.finditer(flat)))
    heads = headings_in(text)
    head_at = [at for at, _title in heads]

    def find(start: int, end: int) -> dict:
        s = starts[bisect.bisect_right(starts, start) - 1]
        e = ends[bisect.bisect_left(ends, end)]
        s, e = _trim_sentence(text, s, e)
        s, e = min(s, start), max(e, end)
        para = breaks[bisect.bisect_right(breaks, s) - 1] if breaks and breaks[0] <= s else 0
        earlier = starts[bisect.bisect_left(starts, para):bisect.bisect_left(starts, s)]
        before = max(para, earlier[-CONTEXT_SENTENCES] if len(earlier) >= CONTEXT_SENTENCES else para)
        h = bisect.bisect_right(head_at, start) - 1
        return {"sentence": (s, e), "before": (before, s), "heading": heads[h][1] if h >= 0 else None}

    return find


def _trim_sentence(text: str, s: int, e: int) -> tuple[int, int]:
    while s < e and text[s].isspace():
        s += 1
    while e > s and text[e - 1].isspace():
        e -= 1
    if e - s > 1 and text[s] == "{" and text[e - 1] == "}":  # \caption{…}
        s, e = s + 1, e - 1
    return s, e


_NON_PROSE = {
    "figure", "table", "wrapfigure", "wraptable", "sidewaysfigure", "sidewaystable", "subfigure", "subtable",
    "longtable", "tabular", "tabularx", "tikzpicture", "equation", "align", "gather", "multline", "eqnarray",
    "lstlisting", "verbatim", "minted", "algorithm", "algorithmic",
}
_ENV = re.compile(r"\\(begin|end)\s*\{([A-Za-z]+)\*?\}")
_CAPTION_ARG = re.compile(r"\\caption\*?\s*+(?:\[[^\]\n]*\])?\s*+(?=\{)")  # possessive: linear


def _group_end(text: str, at: int) -> int:
    """End (after ``}``) of the brace group opening at ``text[at] == "{"`` (escaped braces skipped)."""
    depth, i = 0, at
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        depth += {"{": 1, "}": -1}.get(ch, 0)
        i += 1
        if depth == 0:
            return i
    return len(text)


def float_parts(text: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Where a manuscript is not running prose: the outermost float, table, picture, math and code
    environments (``\\begin`` to ``\\end``), and the ``\\caption{…}`` arguments inside them."""
    masked = mask_comments(text)
    bodies: list[tuple[int, int]] = []
    depth, start = 0, 0
    for m in _ENV.finditer(masked):
        kind, env = m.groups()
        if env not in _NON_PROSE or (kind == "end" and not depth):
            continue
        if kind == "begin":
            start = m.start() if not depth else start
            depth += 1
            continue
        depth -= 1
        if not depth:
            bodies.append((start, m.end()))
    if depth:  # unclosed: the rest of the file
        bodies.append((start, len(text)))
    captions = [(m.end(), _group_end(masked, m.end())) for m in _CAPTION_ARG.finditer(masked)
                if any(s <= m.start() < e for s, e in bodies)]
    return bodies, captions


def float_place(parts: tuple[list[tuple[int, int]], list[tuple[int, int]]], start: int, end: int) -> str:
    """``text`` (running prose), ``caption`` (inside a float's caption) or ``body`` (any other part of a
    float, table, picture, math or code environment) for the range ``[start, end)``."""
    bodies, captions = parts
    if not any(start < e and s < end for s, e in bodies):
        return "text"
    return "caption" if any(s <= start and end <= e for s, e in captions) else "body"


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def cite_sites(text: str) -> list[dict]:
    """Every cite site with its sentence: ``{start, end, line, sentence, keys, cmd, cite_start, cite_end}``.

    ``\\nocite`` has no sentence and is left out (it still counts for unresolved keys)."""
    cites = find_cites(text)
    bounds = boundaries(text, cites)
    out = []
    for c in cites:
        if c["cmd"] == "nocite" or not c["keys"]:
            continue
        s, e = sentence_around(text, c["start"], c["end"], bounds)
        out.append({"start": s, "end": e, "line": line_of(text, c["start"]), "sentence": text[s:e],
                    "keys": c["keys"], "cmd": c["cmd"], "cite_start": c["start"], "cite_end": c["end"]})
    return out


def _keys(cites: list[dict]) -> list[str]:
    return list(dict.fromkeys(k for c in cites for k in c["keys"]))


def claim_context(text: str, start: int, end: int) -> dict:
    """What a new claim on ``[start, end)`` should be: ``{kind, cite_keys, source, sentence,
    sentence_start, sentence_end, line}``.

    Cites inside the selection make it a citation claim (``source`` ``selection``); otherwise cites
    of the sentence(s) around the selection or the cursor do (``source`` ``sentence``: the claim
    should cover the sentence); else a free claim (``source`` None)."""
    cites = [c for c in find_cites(text) if c["cmd"] != "nocite" and c["keys"]]
    bounds = boundaries(text, cites)
    s, e = sentence_around(text, start, end, bounds)
    inside = [c for c in cites if start < end and start < c["end"] and c["start"] < end]
    around = [c for c in cites if s <= c["start"] and c["end"] <= e]
    source = "selection" if inside else "sentence" if around else None
    keys = _keys(inside or around)
    return {"kind": "citation" if keys else "free", "cite_keys": keys, "source": source,
            "sentence": text[s:e], "sentence_start": s, "sentence_end": e, "line": line_of(text, start)}


def strip_cites(text: str) -> str:
    """A sentence without cite commands, ties and simple markup: the claim as a reader states it."""
    return _readable(text, marked=False)


def mark_cites(text: str) -> str:
    """A sentence as :func:`strip_cites`, each cite command a ``[cite: key, …]`` marker where it stands:
    the checker sees which words a citation is attached to."""
    return _readable(text, marked=True)


def _readable(text: str, marked: bool) -> str:
    from ..bibtex import clean_latex

    cites = find_cites(text)
    for c in reversed(cites):
        mark = f" [cite: {', '.join(c['keys'])}]" if marked and c["keys"] else ""
        text = text[:c["start"]] + mark + text[c["end"]:]
    text = mask_comments(text).replace("~", " ")
    text = re.sub(r"(?<!\s)\s+([.,;:!?])", r"\1", clean_latex(text))  # (?<!\s): linear on long runs
    return " ".join(text.split())


def locate_quote(text: str, quote: str, prefix: str = "", suffix: str = "",
                 pos_hint: int | None = None) -> int | None:
    """Start of the best occurrence of ``quote`` (prefix/suffix agreement, then nearest the hint)."""
    if not quote:
        return None
    hits, i = [], text.find(quote)
    while i >= 0:
        hits.append(i)
        i = text.find(quote, i + 1)
    if not hits:
        return None

    def score(pos: int) -> tuple[int, int]:
        agree = int(bool(prefix) and text[:pos].endswith(prefix)) + int(
            bool(suffix) and text[pos + len(quote):].startswith(suffix))
        return -agree, abs(pos - (pos_hint if pos_hint is not None else pos))

    return min(hits, key=score)
