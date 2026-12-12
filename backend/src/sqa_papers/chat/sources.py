"""Citation registry: stable ``[Source n]`` numbers per chat, keyed by item address.

Shape (JSON-serialisable, lives in graph state and in ``chat_sources``)::

    {"map": {"<paper ref>#<item key>": n, ...},
     "items": {"n": Source, ...}}

    Source = {no, address, paper_id, ref, title, key, kind, label, page, quote, locator, matches}

Numbers are ``max + 1`` (not ``len + 1``) so a restored, non-contiguous registry keeps working. The
tools node is the only writer; subagents use a local registry that :func:`merge_into` folds back.
"""

from __future__ import annotations

import re

QUOTE_CHARS = 400
_WS = re.compile(r"\s+")
FIELDS = ("paper_id", "ref", "title", "key", "kind", "label", "page", "quote", "locator")


def new() -> dict:
    return {"map": {}, "items": {}}


def _norm(text: str) -> str:
    return _WS.sub(" ", text or "").strip()


def clip_quote(text: str, limit: int = QUOTE_CHARS) -> str:
    """Whitespace-normalised quote cut at a word boundary, at most ``limit`` chars."""
    text = _norm(text)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    return (cut[:space] if space > limit // 2 else cut) + " …"


def address(ref: str, key: str) -> str:
    return f"{ref}#{key}"


def _next_no(reg: dict) -> int:
    nums = [int(n) for n in reg["items"]]
    return max(nums) + 1 if nums else 1


def register(reg: dict, src: dict, matches: list[str] | None = None) -> int:
    """Register an item (``src`` holds :data:`FIELDS`) and return its number (mutates ``reg``)."""
    addr = address(str(src.get("ref") or src.get("paper_id") or "?"), str(src.get("key") or "?"))
    if addr not in reg["map"]:
        n = _next_no(reg)
        reg["map"][addr] = n
        entry = {k: src.get(k) for k in FIELDS}
        entry.update({"no": n, "address": addr, "quote": clip_quote(src.get("quote") or ""), "matches": []})
        reg["items"][str(n)] = entry
    n = reg["map"][addr]
    if matches:
        info = reg["items"][str(n)]
        seen = {m.lower() for m in info["matches"]}
        for m in matches:
            if m and m.lower() not in seen:
                seen.add(m.lower())
                info["matches"].append(m)
    return n


def items(reg: dict | None) -> list[dict]:
    """All sources ordered by number (the ``sources`` SSE payload)."""
    if not reg:
        return []
    return [dict(reg["items"][k]) for k in sorted(reg["items"], key=int)]


def get(reg: dict | None, n: int) -> dict | None:
    return (reg or {}).get("items", {}).get(str(n))


def numbers(reg: dict | None) -> set[int]:
    return {int(k) for k in (reg or {}).get("items", {})}


def restore(source_list: list[dict]) -> dict:
    """A registry from persisted sources, keeping their ORIGINAL numbers."""
    reg = new()
    for s in source_list or []:
        try:
            n = int(s["no"])
        except (KeyError, TypeError, ValueError):
            continue
        addr = s.get("address") or address(str(s.get("ref")), str(s.get("key")))
        reg["map"][addr] = n
        reg["items"][str(n)] = {**s, "no": n, "address": addr, "matches": list(s.get("matches") or [])}
    return reg


def copy(reg: dict | None) -> dict:
    out = new()
    if reg:
        out["map"] = dict(reg.get("map") or {})
        out["items"] = {
            k: {**v, "matches": list(v.get("matches") or [])} for k, v in (reg.get("items") or {}).items()
        }
    return out


def merge_into(parent: dict, child: dict) -> dict[int, int]:
    """Fold ``child`` into ``parent`` (mutating it); returns ``{child_no: parent_no}``."""
    return {int(s["no"]): register(parent, s, s.get("matches")) for s in items(child)}


def subset(reg: dict | None, nos: list[int]) -> list[dict]:
    """The registry entries of ``nos`` (unknown numbers skipped), in the given order."""
    out = []
    for n in nos:
        s = get(reg, n)
        if s is not None:
            out.append(dict(s))
    return out
