"""Document order of places in a project: the main file read from the top, ``\\input``/``\\include``d
files where they are included (recursively), files the main file never reaches after it by path.

``order_key(file_id, offset)`` gives a tuple of ints that sorts places that way (the Verify queue
lists claims in reading order).
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Callable

from . import latex
from . import project as P

_INCLUDE = re.compile(r"\\(?:input|include|subfile)\s*\{([^{}\n]+)\}")
_UNREACHED = 10**9
MAX_DEPTH = 12


def _target(name: str, by_path: dict[str, dict]) -> dict | None:
    name = posixpath.normpath(name.strip())
    for candidate in (name, f"{name}.tex"):
        if candidate in by_path:
            return by_path[candidate]
    return None


def prefixes(conn, project_id: str) -> dict[str, tuple[int, ...]]:
    """file id → sort prefix of the file's own offsets (see module doc)."""
    row = conn.execute("SELECT main_path FROM projects WHERE id = %s", (str(project_id),)).fetchone()
    files = P.tex_files(conn, project_id)
    by_path = {f["path"]: f for f in files}
    out: dict[str, tuple[int, ...]] = {}

    def walk(file: dict, prefix: tuple[int, ...]) -> None:
        if str(file["id"]) in out or len(prefix) > MAX_DEPTH:
            return
        out[str(file["id"])] = prefix
        text = latex.mask_comments(P.read_text(conn, file["id"]))
        for m in _INCLUDE.finditer(text):
            child = _target(m.group(1), by_path)
            if child is not None:
                walk(child, (*prefix, m.start()))

    main = by_path.get((row or {}).get("main_path") or "main.tex")
    if main is not None:
        walk(main, (0,))
    for rank, f in enumerate(sorted(files, key=lambda f: f["path"])):
        out.setdefault(str(f["id"]), (_UNREACHED + rank,))
    return out


def order_key(conn, project_id: str) -> Callable[[str | None, int | None], tuple[int, ...]]:
    """A key function ``(file_id, offset) → tuple`` for sorting places in reading order."""
    pre = prefixes(conn, project_id)
    last = (2 * _UNREACHED,)

    def key(file_id: str | None, offset: int | None) -> tuple[int, ...]:
        base = pre.get(str(file_id)) if file_id else None
        return (*base, int(offset or 0)) if base is not None else (*last, int(offset or 0))

    return key
