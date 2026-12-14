"""Source evidence addresses (ADR 2 §2): one parser for the tools, the REST routes, the sidecar, the
chat and the report.

::

    src:<key>@<version>#<selector>      stored and shown form (<version> = first 12 hex of the sha256)
    src:<key>#<selector>                input: the head version at attach time
    src:<key>@v3#<selector>             input: the version by its sequence number
    file:<path>[@<version>]#<selector>  input alias: a project file (registered as a source once)

No ``#<selector>`` (or an empty one) cites the whole source. Selectors and their locators:

=====================  =========================  ==================================================
``L10`` / ``L10-L42``  code, logs, notes          ``{kind: "lines", start, end}``
``row:3`` / ``row:3-7``  CSV/TSV (data rows)      ``{kind: "rows", start, end}``
``col:f1`` / ``col:2``   CSV/TSV                  ``{kind: "rows", cols: [...]}``
``cell:4:f1``          CSV/TSV                    ``{kind: "rows", start, end, cols}``
``key:/rq1/precision``  JSON (RFC 6901 pointer)   ``{kind: "pointer", path}``
``p:3``, ``s:14``, ``sec:2``  web, notes          ``{kind: "passage", unit, start, end}``
``rect:x0,y0,x1,y1``   images (pixels)            ``{kind: "rect", rects: [[...]], unit: "px"}``
``el:<id>``            HTML artefacts             ``{kind: "element", id}``
=====================  =========================  ==================================================

Which selectors a kind accepts is its resolver's business (``sources.resolve``); this module only
parses, validates the shape and writes the canonical form (``L10-L10`` → ``L10``, ``L10-42`` →
``L10-L42``), so equal spans have equal selectors.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..access.common import AccessError

SCHEMES = ("src", "file")
VERSION_HEX = 12
KEY_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
_VERSION_RE = re.compile(r"v[1-9][0-9]{0,8}|[0-9a-f]{6,64}")
_LINES = re.compile(r"L([1-9][0-9]*)(?:-L?([1-9][0-9]*))?")
_ROWS = re.compile(r"row:([1-9][0-9]*)(?:-([1-9][0-9]*))?")
_COL = re.compile(r"col:(.+)")
_CELL = re.compile(r"cell:([1-9][0-9]*):(.+)")
_PASSAGE = re.compile(r"(p|s):([1-9][0-9]*)(?:-(?:\1:)?([1-9][0-9]*))?")
_SECTION = re.compile(r"sec:([1-9][0-9]*(?:\.[0-9]+)*)")
_NUM = r"-?[0-9]+(?:\.[0-9]+)?"
_RECT = re.compile(rf"rect:({_NUM}),({_NUM}),({_NUM}),({_NUM})")
_ELEMENT = re.compile(r"el:([A-Za-z][\w:.-]{0,199})")
MAX_SELECTOR = 500


def invalid(detail: str) -> AccessError:
    return AccessError(detail, "invalid", 422)


@dataclass(frozen=True)
class Address:
    """A parsed source address. ``target`` is the key (``src``) or the project path (``file``);
    ``version`` is a hex prefix, ``v<n>`` or None (the head); ``selector`` is canonical ('' = whole)."""

    scheme: str
    target: str
    version: str | None
    selector: str

    def __str__(self) -> str:
        version = f"@{self.version}" if self.version else ""
        return f"{self.scheme}:{self.target}{version}" + (f"#{self.selector}" if self.selector else "")


def is_source_address(text: str | None) -> bool:
    """``src:…`` or ``file:…`` (anything else is a paper address ``<ref>#<item key>``)."""
    return str(text or "").strip().lower().startswith(tuple(f"{s}:" for s in SCHEMES))


def join(ident: str, selector: str | None) -> str:
    """``("src:eval-py", "L3")`` → ``src:eval-py#L3`` (the paper tools' ``paper`` + ``item_key`` pair)."""
    ident, selector = str(ident or "").strip(), str(selector or "").strip()
    return f"{ident}#{selector}" if selector and "#" not in ident else ident


def parse(text: str) -> Address:
    """Parse and validate an address; anything malformed is a 422 naming the expected form."""
    raw = str(text or "").strip()
    scheme, sep, rest = raw.partition(":")
    scheme = scheme.lower()
    if not sep or scheme not in SCHEMES:
        raise invalid(f"not a source address: {raw[:80]!r} (src:<key>[@<version>][#<selector>])")
    target, _, selector = rest.partition("#")
    target, version = _split_version(target.strip(), scheme)
    if scheme == "src" and not KEY_RE.fullmatch(target):
        raise invalid(f"source key {target[:80]!r}: lower-case letters, digits and '-'")
    if scheme == "file":
        target = target.strip().lstrip("/")
        if not target or ".." in target.split("/"):
            raise invalid(f"file:<path> needs a project path, got {target[:80]!r}")
    return Address(scheme, target, version, canonical(selector))


def _split_version(target: str, scheme: str) -> tuple[str, str | None]:
    head, at, version = target.rpartition("@")
    if not at:
        return target, None
    if not _VERSION_RE.fullmatch(version.lower()):
        if scheme == "file":
            return target, None  # an '@' inside a path
        raise invalid(f"version {version[:40]!r}: v<n> or the hex prefix of the version's sha256")
    return head, version.lower()


def format_address(key: str, sha256: str, selector: str = "") -> str:
    """The stored and shown form ``src:<key>@<sha12>[#<selector>]``."""
    return str(Address("src", key, sha256[:VERSION_HEX], selector))


def canonical(selector: str | None) -> str:
    """The canonical spelling of a selector ('' = whole source); 422 when it has no known shape."""
    sel = str(selector or "").strip()
    if not sel:
        return ""
    if len(sel) > MAX_SELECTOR:
        raise invalid("selector is too long")
    parsed = parse_selector(sel)
    return _spell(parsed, sel)


def _spell(p: dict, raw: str) -> str:
    kind = p["kind"]
    if kind == "lines":
        return f"L{p['start']}" if p["start"] == p["end"] else f"L{p['start']}-L{p['end']}"
    if kind == "rows" and "start" in p and not p.get("cols"):
        return f"row:{p['start']}" if p["start"] == p["end"] else f"row:{p['start']}-{p['end']}"
    if kind == "passage":
        unit = p["unit"]
        return f"{unit}:{p['start']}" if p["start"] == p["end"] else f"{unit}:{p['start']}-{p['end']}"
    return raw


def parse_selector(selector: str) -> dict:
    """The locator-shaped dict of a selector (see the module table); 422 when malformed."""
    sel = str(selector or "").strip()
    if not sel:
        return {"kind": "whole"}
    for parse_one in (_lines, _rows, _passage, _rect, _element, _pointer):
        found = parse_one(sel)
        if found is not None:
            return found
    raise invalid(f"selector {sel[:80]!r}: use L10-L42, row:3-7, col:<name>, cell:<row>:<col>, "
                  "key:/json/pointer, p:<n>, s:<n>, sec:<n>, rect:x0,y0,x1,y1 or el:<id>")


def _range(start: str, end: str | None, what: str) -> tuple[int, int]:
    a, b = int(start), int(end) if end else int(start)
    if b < a:
        raise invalid(f"{what} range ends before it starts")
    return a, b


def _lines(sel: str) -> dict | None:
    m = _LINES.fullmatch(sel)
    if not m:
        return None
    a, b = _range(m.group(1), m.group(2), "line")
    return {"kind": "lines", "start": a, "end": b}


def _rows(sel: str) -> dict | None:
    if m := _ROWS.fullmatch(sel):
        a, b = _range(m.group(1), m.group(2), "row")
        return {"kind": "rows", "start": a, "end": b}
    if m := _CELL.fullmatch(sel):
        row = int(m.group(1))
        return {"kind": "rows", "start": row, "end": row, "cols": [_col(m.group(2))]}
    if m := _COL.fullmatch(sel):
        return {"kind": "rows", "cols": [_col(m.group(1))]}
    return None


def _col(value: str) -> str | int:
    value = value.strip()
    if not value:
        raise invalid("a column needs a name or a 1-based number")
    return int(value) if value.isdigit() else value


def _passage(sel: str) -> dict | None:
    if m := _SECTION.fullmatch(sel):
        return {"kind": "passage", "unit": "sec", "start": m.group(1), "end": m.group(1)}
    m = _PASSAGE.fullmatch(sel)
    if not m:
        return None
    a, b = _range(m.group(2), m.group(3), "passage")
    return {"kind": "passage", "unit": m.group(1), "start": a, "end": b}


def _rect(sel: str) -> dict | None:
    m = _RECT.fullmatch(sel)
    if not m:
        return None
    x0, y0, x1, y1 = (float(v) for v in m.groups())
    if x1 <= x0 or y1 <= y0:
        raise invalid("rect:x0,y0,x1,y1 needs x0 < x1 and y0 < y1")
    return {"kind": "rect", "rects": [[x0, y0, x1, y1]], "unit": "px"}


def _element(sel: str) -> dict | None:
    m = _ELEMENT.fullmatch(sel)
    return {"kind": "element", "id": m.group(1)} if m else None


def _pointer(sel: str) -> dict | None:
    if not sel.startswith("key:"):
        return None
    path = sel[4:]
    if path and not path.startswith("/"):
        raise invalid("key:<JSON pointer> starts with '/' (RFC 6901), e.g. key:/rq1/precision")
    return {"kind": "pointer", "path": path}
