"""The document outline for agents: headings in reading order, following ``\\input``/``\\include``/
``\\subfile`` from the main file (the editor's outline panel does the same in the browser)."""

from __future__ import annotations

import re

LEVELS = ("part", "chapter", "section", "subsection", "subsubsection", "paragraph")
_HEADING = re.compile(r"\\(" + "|".join(LEVELS) + r")\*?\s*+(?:\[[^\]]*\])?\s*+\{")  # possessive: linear
_INCLUDE = re.compile(r"\\(?:input|include|subfile)\s*\{([^}]+)\}")
_LABEL = re.compile(r"\\label\s*\{([^}]+)\}")
_COMMENT = re.compile(r"(?<!\\)%.*")
MAX_ENTRIES = 500


def _braced(text: str, start: int) -> str:
    """The text of the group opened just before ``start`` (balanced braces)."""
    depth, i = 1, start
    while i < len(text) and depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return " ".join(text[start:i - 1 if depth == 0 else i].split())


def _resolve(name: str, texts: dict[str, str]) -> str | None:
    name = name.strip().lstrip("./")
    for candidate in (name, f"{name}.tex"):
        if candidate in texts:
            return candidate
    return None


def _walk(path: str, texts: dict[str, str], seen: set[str], out: list[dict]) -> None:
    seen.add(path)
    for no, raw in enumerate(texts[path].split("\n"), 1):
        line = _COMMENT.sub("", raw)
        events = [(m.start(), "h", m) for m in _HEADING.finditer(line)]
        events += [(m.start(), "i", m) for m in _INCLUDE.finditer(line)]
        for _pos, kind, m in sorted(events, key=lambda e: e[0]):
            if len(out) >= MAX_ENTRIES:
                return
            if kind == "h":
                label = _LABEL.search(line, m.end())
                out.append({"level": m.group(1), "depth": LEVELS.index(m.group(1)),
                            "title": _braced(line, m.end()), "path": path, "line": no,
                            "label": label.group(1) if label else None})
                continue
            target = _resolve(m.group(1), texts)
            if target and target not in seen:
                _walk(target, texts, seen, out)


def outline(texts: dict[str, str], main_path: str | None) -> dict:
    """``texts``: path → content of the project's .tex files. Starts at ``main_path`` (else every file
    in path order); files no root includes are listed afterwards under ``unreached``."""
    out: list[dict] = []
    seen: set[str] = set()
    roots = [main_path] if main_path in texts else sorted(texts)
    for root in roots:
        if root not in seen:
            _walk(root, texts, seen, out)
    unreached = sorted(p for p in texts if p not in seen)
    return {"main_path": main_path, "entries": out, "truncated": len(out) >= MAX_ENTRIES,
            "unreached": unreached}


def headings_in(text: str) -> list[tuple[int, str]]:
    """``(offset, title)`` of every heading in one file's text, in order (comments skipped): the
    section a claim stands in, for the checker's context (``latex.context_finder``)."""
    masked = _COMMENT.sub(lambda m: " " * len(m.group(0)), text)
    return [(m.start(), _braced(masked, m.end())) for m in _HEADING.finditer(masked)]
