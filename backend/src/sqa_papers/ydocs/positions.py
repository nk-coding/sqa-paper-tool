"""Yjs ``RelativePosition`` bytes for code point offsets of a file's ``Y.Text`` — and back.

The bytes are exactly what Yjs ``encodeRelativePosition`` writes and
``decodeRelativePosition`` reads, so browser and server share anchors:
``00 <client> <clock> <assoc>`` (item) or ``01 "content" <assoc>`` (start/end of the text).

pycrdt's own ``sticky_index``/``get_index`` mix UTF-8 byte and UTF-16 offsets inside an
item (wrong positions after any non-ASCII character; panics at the end of the text), so we
do not use them. Instead we insert *probe* characters into a throw-away copy of the document:

- encode: insert a probe at the offset and read the item ids it was attached to
  (``origin`` = character left of the offset, ``rightOrigin`` = character right of it);
- decode: integrate a hand-written probe item whose ``origin`` is the referenced character
  and see where it lands (a probe from the smallest client id stays right after its origin).
  Each probe is a character the text does not contain: private use first, then any other code
  point, so a text full of private-use characters still decodes (in smaller chunks if need be).

Assoc follows Yjs: ``AFTER`` (0, default) sticks to the character right of the offset,
``BEFORE`` (-1) to the character left of it.
"""

from __future__ import annotations

import bisect
import hashlib
import threading
from collections import OrderedDict
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import chain, islice

from pycrdt import Doc

from . import lib0
from .text import ROOT, byte_offset, load_doc

AFTER = 0
BEFORE = -1
_PROBE_BASE = 0xE000  # private use area
_PROBE_SPAN = 6400
# Probe candidates, every Unicode scalar value once: private use (BMP, planes 15-16) first.
_PROBE_RANGES = ((0xE000, 0xF900), (0xF0000, 0x110000), (0x0, 0xD800), (0xF900, 0xF0000))
_CONTENT_STRING = 4
# Decoded positions of the newest document states (``decode``): state digest → position bytes → offset.
_KEEP_STATES = 32
_decoded: OrderedDict[bytes, dict[bytes, int | None]] = OrderedDict()
_decode_lock = threading.Lock()


@dataclass(frozen=True)
class Rel:
    client: int | None  # None: relative to the start/end of the text
    clock: int
    assoc: int


def type_rel(assoc: int) -> bytes:
    return lib0.var_uint(1) + lib0.var_string(ROOT) + lib0.var_int(assoc)


def item_rel(client: int, clock: int, assoc: int) -> bytes:
    return lib0.var_uint(0) + lib0.var_uint(client) + lib0.var_uint(clock) + lib0.var_int(assoc)


def parse_rel(data: bytes) -> Rel | None:
    try:
        r = lib0.Reader(data)
        kind = r.var_uint()
        if kind == 0:
            client, clock = r.var_uint(), r.var_uint()
            return Rel(client, clock, r.var_int() if not r.done() else AFTER)
        if kind == 1 and r.var_string() == ROOT:
            return Rel(None, 0, r.var_int() if not r.done() else AFTER)
    except (IndexError, UnicodeDecodeError):
        return None
    return None


def state_vector(doc: Doc) -> dict[int, int]:
    r = lib0.Reader(doc.get_state())
    return {r.var_uint(): r.var_uint() for _ in range(r.var_uint())}


def delete_set(doc: Doc) -> dict[int, list[tuple[int, int]]]:
    """Deleted ranges per client, sorted: an update relative to the full state carries only the delete set."""
    r = lib0.Reader(doc.get_update(doc.get_state()))
    if r.var_uint():  # struct section: empty relative to the full state
        raise ValueError("unexpected structs in a state-relative update")
    out: dict[int, list[tuple[int, int]]] = {}
    for _ in range(r.var_uint()):
        client = r.var_uint()
        out[client] = sorted((r.var_uint(), r.var_uint()) for _ in range(r.var_uint()))
    return out


def _is_deleted(ds: dict[int, list[tuple[int, int]]], client: int, clock: int) -> bool:
    ranges = ds.get(client, [])  # sorted and disjoint; a much edited text has thousands
    i = bisect.bisect_right(ranges, clock, key=lambda r: r[0]) - 1
    return i >= 0 and clock < ranges[i][0] + ranges[i][1]


def _probe_doc(state: bytes | None, own: bool):
    """A copy of the document plus the smallest unused client id (a probe from it sorts first).

    ``own``: the copy itself writes as the probe client (encode); otherwise probes arrive as
    remote updates (decode) and the copy keeps a client id of its own.
    """
    used = state_vector(load_doc(state)[0]) if state else {}
    probe = next(c for c in range(len(used) + 1) if c not in used)
    return probe, *load_doc(state, client_id=probe if own else probe + 1 + max(used, default=0))


def _read_probe(update: bytes) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
    """(origin, rightOrigin) ids of the single item in a probe insert's update."""
    r = lib0.Reader(update)
    r.var_uint(), r.var_uint(), r.var_uint(), r.var_uint()  # clients, structs, client, clock
    info = r.byte()
    origin = (r.var_uint(), r.var_uint()) if info & 0x80 else None
    right = (r.var_uint(), r.var_uint()) if info & 0x40 else None
    return origin, right


def encode(state: bytes | None, positions: list[tuple[int, int]]) -> list[bytes]:
    """RelativePosition bytes for ``(index, assoc)`` pairs (code point offsets of the current text)."""
    _, doc, text = _probe_doc(state, own=True)
    current = str(text)
    attached: dict[int, tuple] = {}
    for index in sorted({max(0, min(i, len(current))) for i, _ in positions}, reverse=True):
        before = doc.get_state()
        text.insert(byte_offset(current, index), chr(_PROBE_BASE))
        attached[index] = _read_probe(doc.get_update(before))
    out = []
    for index, assoc in positions:
        origin, right = attached[max(0, min(index, len(current)))]
        target = right if assoc >= 0 else origin
        out.append(type_rel(assoc) if target is None else item_rel(*target, assoc))
    return out


def _probe_update(probe_client: int, clock: int, origin: tuple[int, int], char: str) -> bytes:
    return (lib0.var_uint(1) + lib0.var_uint(1) + lib0.var_uint(probe_client) + lib0.var_uint(clock)
            + bytes([0x80 | _CONTENT_STRING]) + lib0.var_uint(origin[0]) + lib0.var_uint(origin[1])
            + lib0.var_string(char) + lib0.var_uint(0))


def decode(state: bytes | None, rels: list[bytes | None]) -> list[int | None]:
    """Code point offsets for RelativePosition bytes (None: malformed or unknown to this document).

    An offset depends on the document state and the position alone, so it is kept for the newest states:
    opening a project asks for the same claims' anchors in several requests at once, and the first one
    decodes them for all (the others wait for it; they would only compete for the interpreter)."""
    digest = hashlib.sha256(state or b"").digest()
    with _decode_lock:
        known = _decoded.setdefault(digest, {})
        _decoded.move_to_end(digest)
        missing = list(dict.fromkeys(r for r in rels if r and r not in known))
        if missing:
            known.update(zip(missing, _decode(state, missing), strict=True))
        while len(_decoded) > _KEEP_STATES:
            _decoded.popitem(last=False)
        return [known[r] if r else None for r in rels]


def _decode(state: bytes | None, rels: list[bytes]) -> list[int | None]:
    current = str(load_doc(state)[1])
    chars = list(islice(_free_chars(set(current)), _PROBE_SPAN // 2))
    if not chars:  # the text holds every Unicode scalar value: no probe can be told apart
        return [_type_offset(r, len(current)) for r in rels]
    out: list[int | None] = []
    for start in range(0, len(rels), len(chars)):
        out.extend(_decode_chunk(state, rels[start:start + len(chars)], chars))
    return out


def _free_chars(used: set[str]) -> Iterator[str]:
    """Characters the text does not contain, private use first."""
    codes = chain.from_iterable(range(*r) for r in _PROBE_RANGES)
    return (ch for ch in map(chr, codes) if ch not in used)


def _type_offset(data: bytes | None, length: int) -> int | None:
    rel = parse_rel(data) if data else None
    if rel is None or rel.client is not None:
        return None
    return length if rel.assoc >= 0 else 0


def _decode_chunk(state: bytes | None, rels: list[bytes | None], chars: list[str]) -> list[int | None]:
    probe, doc, text = _probe_doc(state, own=False)
    current = str(text)
    sv, ds = state_vector(doc), delete_set(doc)
    parsed = [parse_rel(r) if r else None for r in rels]
    probes: dict[int, tuple[str, bool]] = {}
    clock = 0
    for i, rel in enumerate(parsed):
        if rel is None or rel.client is None or rel.clock >= sv.get(rel.client, 0):
            continue
        char = chars[len(probes)]
        doc.apply_update(_probe_update(probe, clock, (rel.client, rel.clock), char))
        clock += 2 if ord(char) > 0xFFFF else 1  # Yjs clocks count UTF-16 code units
        probes[i] = (char, _is_deleted(ds, rel.client, rel.clock))
    landed = _landing_offsets(str(text), {c for c, _ in probes.values()})
    after = {i: landed[char] for i, (char, deleted) in probes.items()}
    if current and max(current) > "\uffff":
        after.update(_astral_fix(state, current, {i: (parsed[i], after[i]) for i, (_, deleted)
                                                  in probes.items() if not deleted}))
    out: list[int | None] = []
    for i, rel in enumerate(parsed):
        if rel is not None and rel.client is None:
            out.append(len(current) if rel.assoc >= 0 else 0)
        elif i not in probes:
            out.append(None)
        else:
            at = after[i]
            out.append(at - 1 if rel.assoc >= 0 and not probes[i][1] else at)
    return out


def _astral_fix(state: bytes | None, current: str, landed: dict[int, tuple[Rel, int]]) -> dict[int, int]:
    """Exact landing offsets (just after the referenced character) where astral characters precede it.

    pycrdt splits a string item at a code point offset where Yjs clocks count UTF-16 units, so a probe
    whose origin follows an astral character in the same item lands too far right, by at most the
    number of astral characters before it. The candidates in that window are encoded (which is
    exact) and the one carrying the referenced id wins.
    """
    astral = [0]
    for ch in current:
        astral.append(astral[-1] + (ord(ch) > 0xFFFF))
    window = {i: range(max(0, at - 2 - astral[at]), at) for i, (_, at) in landed.items()}
    candidates = sorted({k for r in window.values() for k in r if k < len(current)})
    ids = dict(zip(candidates, map(parse_rel, encode(state, [(k, AFTER) for k in candidates])), strict=True))
    fixed: dict[int, int] = {}
    for i, (rel, at) in landed.items():
        hit = next((k for k in window[i] if _covers(ids.get(k), current[k], rel)), None)
        fixed[i] = at if hit is None else hit + 1
    return fixed


def _covers(char_id: Rel | None, char: str, rel: Rel) -> bool:
    """Whether the character with id ``char_id`` holds ``rel``'s clock (an astral one holds two)."""
    width = 2 if ord(char) > 0xFFFF else 1
    return char_id is not None and char_id.client == rel.client and 0 <= rel.clock - char_id.clock < width


def _landing_offsets(probed: str, chars: set[str]) -> dict[str, int]:
    """Offset of each probe in the original text (the other probes removed)."""
    found: dict[str, int] = {}
    for at, ch in enumerate(probed):
        if ch in chars:
            found[ch] = at - len(found)
    return found
