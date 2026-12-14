"""JSON documents of ``data`` sources: parsing under limits, RFC 6901 pointers, subtree spans.

A document is parsed once per version and process (cached by hash), at most :data:`MAX_DEPTH` levels
of arrays and objects deep (ADR 2 §9). ``key:<pointer>`` cites a subtree (``key:`` alone, or no
selector, the whole document). The span hashes canonical JSON (sorted keys, no spaces), so reordering
the keys of an object or re-indenting the file changes nothing; the span's ``text`` is the subtree
pretty-printed (2 spaces, keys in document order), cut after :data:`MAX_TEXT` characters. Following a
new version keeps the pointer: it maps when the pointer still resolves.
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from itertools import islice
from typing import Any

from ... import blobs
from ...access.common import AccessError

MAX_DEPTH = 64
MAX_TEXT = 16_000
MAX_PREVIEW = 80
_INDEX = re.compile(r"0|[1-9][0-9]*")


def _bad(detail: str, code: str = "invalid", status: int = 422) -> AccessError:
    return AccessError(detail, code, status)


def check_depth(doc: Any) -> None:
    """422 when arrays and objects nest deeper than :data:`MAX_DEPTH` (iterative: no recursion)."""
    stack = [(doc, 1)] if isinstance(doc, (dict, list)) else []
    while stack:
        node, depth = stack.pop()
        if depth > MAX_DEPTH:
            raise _bad(f"the JSON nests deeper than {MAX_DEPTH} levels")
        children = node.values() if isinstance(node, dict) else node
        stack.extend((c, depth + 1) for c in children if isinstance(c, (dict, list)))


def parse(data: bytes) -> Any:
    """The document of UTF-8 JSON bytes; 422 when it is no JSON or nests too deep."""
    try:
        doc = json.loads(data)
    except RecursionError as exc:
        raise _bad(f"the JSON nests deeper than {MAX_DEPTH} levels") from exc
    except json.JSONDecodeError as exc:
        raise _bad(f"not valid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})") from exc
    except (UnicodeDecodeError, ValueError) as exc:
        raise _bad(f"not valid JSON: {exc}") from exc
    check_depth(doc)
    return doc


@lru_cache(maxsize=4)
def document(sha256: str) -> Any:
    return parse(blobs.read(sha256))


def tokens(path: str) -> list[str]:
    return [t.replace("~1", "/").replace("~0", "~") for t in path[1:].split("/")] if path else []


def escape(token: str) -> str:
    return token.replace("~", "~0").replace("/", "~1")


def lookup(doc: Any, path: str) -> Any:
    """The node a JSON pointer names; 422 when it is not in the document."""
    node = doc
    for tok in tokens(path):
        if isinstance(node, dict) and tok in node:
            node = node[tok]
        elif isinstance(node, list) and _INDEX.fullmatch(tok) and int(tok) < len(node):
            node = node[int(tok)]
        else:
            raise _bad(f"key:{path} is not in the document")
    return node


def kind_of(node: Any) -> str:
    if isinstance(node, dict):
        return "object"
    if isinstance(node, list):
        return "array"
    if isinstance(node, bool):
        return "boolean"
    if node is None:
        return "null"
    return "number" if isinstance(node, (int, float)) else "string"


def pretty(node: Any, limit: int = MAX_TEXT) -> tuple[str, bool]:
    """``(text, cut)``: the node indented, stopped once ``limit`` characters are written."""
    out, size = [], 0
    for chunk in json.JSONEncoder(indent=2, ensure_ascii=False).iterencode(node):
        out.append(chunk)
        size += len(chunk)
        if size > limit:
            return "".join(out)[:limit].rstrip() + "\n…", True
    return "".join(out), False


def digest(node: Any) -> str:
    """sha256 of the canonical JSON of a node, encoded in chunks (never one big string)."""
    h = hashlib.sha256()
    encoder = json.JSONEncoder(sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    for chunk in encoder.iterencode(node):
        h.update(chunk.encode("utf-8"))
    return h.hexdigest()


def _child(path: str, key: str | int, value: Any) -> dict:
    container = isinstance(value, (dict, list))
    preview = None if container else json.dumps(value, ensure_ascii=False)[:MAX_PREVIEW]
    return {"key": key, "pointer": f"{path}/{escape(str(key))}", "type": kind_of(value),
            "size": len(value) if container else None, "preview": preview}


def children(node: Any, path: str, offset: int, limit: int) -> dict:
    """A window of a node's children for a tree viewer (each with its pointer)."""
    if isinstance(node, dict):
        items = list(islice(node.items(), offset, offset + limit))
    elif isinstance(node, list):
        items = list(enumerate(node[offset:offset + limit], offset))
    else:
        items = []
    total = len(node) if isinstance(node, (dict, list)) else 0
    return {"children": [_child(path, k, v) for k, v in items], "children_total": total,
            "offset": offset, "limit": limit, "more": offset + len(items) < total}
