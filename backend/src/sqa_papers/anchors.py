"""Edit-surviving text anchors for comments, claims and suggestions (table ``anchors``).

An anchor keeps two positions and a fallback:

- ``rel_start``/``rel_end``: Yjs RelativePosition bytes (start sticks to its first character,
  end to its last), identical on server (``ydocs.positions``) and browser (``lib/collab/relpos``);
- ``quote`` + 32-character ``prefix``/``suffix`` (W3C TextQuote) + ``pos_hint``.

``original_quote``/``original_path``/``created_at`` record what the anchor was first placed on; triggers
(migration 030) set them on insert and keep them on every update, re-attach included
(``writing.anchor_origin`` finds the git snapshot showing it).

Resolving: sticky positions → verify the quote survived there (similar, or still contained in order:
a range that grew by insertions stays the same passage) → fuzzy search in the same file →
in all text files of the project → orphaned. After a good resolve the quote, context,
position hint and (for moved anchors) the relative positions are refreshed, and the state
(``ok``/``fuzzy``/``orphaned``) and confidence are stored. An anchor once found by fuzzy
search stays ``fuzzy`` until it is re-created or re-attached by a person (``reattach``: same id,
state ``ok``). ``start``/``end`` are Python string (code point) offsets; browsers should place
highlights from ``rel_start``/``rel_end``.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass

import psycopg

from .ydocs import positions, store, textquote
from .ydocs.text import load_doc

OK_SIMILARITY = 0.6  # sticky range text vs stored quote
WEAK_SIMILARITY = 0.4  # kept as 'fuzzy' when no better match exists
OTHER_FILE_FACTOR = 0.95


@dataclass
class _File:
    id: str
    path: str
    state: bytes
    text: str


class _Files:
    """Text files of one project, loaded on first use."""

    def __init__(self, conn: psycopg.Connection, project_id: str) -> None:
        self.conn, self.project_id = conn, str(project_id)
        self._paths: dict[str, str] | None = None
        self._loaded: dict[str, _File] = {}
        self.decoded: dict[str, tuple[int | None, int | None]] = {}  # anchor id -> sticky offsets

    def decode_all(self, rows: list[dict]) -> None:
        """Decode the sticky positions of many anchors with one probe pass per file."""
        by_file: dict[str, list[dict]] = {}
        for row in rows:
            if row["file_id"] and row["rel_start"] is not None and row["rel_end"] is not None:
                by_file.setdefault(str(row["file_id"]), []).append(row)
        for file_id, group in by_file.items():
            f = self.get(file_id)
            if f is None:
                continue
            rels = [bytes(r[k]) for r in group for k in ("rel_start", "rel_end")]
            offsets = positions.decode(f.state, rels)
            for i, row in enumerate(group):
                self.decoded[str(row["id"])] = (offsets[2 * i], offsets[2 * i + 1])

    def paths(self) -> dict[str, str]:
        if self._paths is None:
            rows = self.conn.execute(
                "SELECT id, path FROM project_files WHERE project_id = %s AND kind = 'text' ORDER BY path",
                (self.project_id,),
            ).fetchall()
            self._paths = {str(r["id"]): r["path"] for r in rows}
        return self._paths

    def get(self, file_id) -> _File | None:
        file_id = str(file_id) if file_id else None
        if file_id not in self.paths():
            return None
        if file_id not in self._loaded:
            state = store.load_state(self.conn, file_id)
            text = str(load_doc(state)[1])
            self._loaded[file_id] = _File(file_id, self.paths()[file_id], state, text)
        return self._loaded[file_id]


def _insert(conn: psycopg.Connection, project_id: str, f: _File, start: int, end: int,
            rels: tuple[bytes, bytes]) -> str:
    prefix, suffix = textquote.context(f.text, start, end)
    row = conn.execute(  # original_quote/original_path: set by the insert trigger (migration 030)
        "INSERT INTO anchors (project_id, file_id, rel_start, rel_end, quote, prefix, suffix, pos_hint) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (project_id, f.id, rels[0], rels[1], f.text[start:end], prefix, suffix, start),
    ).fetchone()
    return str(row["id"])


def _file_or_raise(conn: psycopg.Connection, project_id: str, file_id: str) -> _File:
    f = _Files(conn, project_id).get(file_id)
    if f is None:
        raise ValueError("not a text file of this project")
    return f


def create(conn: psycopg.Connection, project_id: str, file_id: str, start: int, end: int) -> str:
    """Anchor ``[start, end)`` (code point offsets of the current text); returns the anchor id."""
    f = _file_or_raise(conn, project_id, file_id)
    if not 0 <= start <= end <= len(f.text):
        raise ValueError(f"range ({start}, {end}) outside the text (length {len(f.text)})")
    rels = positions.encode(f.state, [(start, positions.AFTER), (end, positions.BEFORE)])
    return _insert(conn, project_id, f, start, end, (rels[0], rels[1]))


def create_from_client(conn: psycopg.Connection, project_id: str, file_id: str,
                       rel_start: bytes, rel_end: bytes) -> str:
    """Anchor from browser Yjs RelativePositions (``ValueError`` if the server cannot place them)."""
    f = _file_or_raise(conn, project_id, file_id)
    start, end = positions.decode(f.state, [rel_start, rel_end])
    if start is None or end is None:
        raise ValueError("positions unknown to the server (not synced yet?)")
    start, end = min(start, end), max(start, end)
    return _insert(conn, project_id, f, start, end, (bytes(rel_start), bytes(rel_end)))


def _rewrite(conn: psycopg.Connection, anchor_id: str, f: _File, start: int, end: int,
             rels: tuple[bytes, bytes]) -> dict:
    """Point an existing anchor at ``[start, end)`` of ``f``: a confirmed, exact position."""
    prefix, suffix = textquote.context(f.text, start, end)
    conn.execute(
        "UPDATE anchors SET file_id = %s, rel_start = %s, rel_end = %s, quote = %s, prefix = %s, "
        "suffix = %s, pos_hint = %s, state = 'ok', confidence = 1, updated_at = now() WHERE id = %s",
        (f.id, rels[0], rels[1], f.text[start:end], prefix, suffix, start, anchor_id),
    )
    return resolve(conn, anchor_id)


def _project_of(conn: psycopg.Connection, anchor_id: str) -> str:
    row = conn.execute("SELECT project_id FROM anchors WHERE id = %s", (anchor_id,)).fetchone()
    if row is None:
        raise LookupError(f"anchor {anchor_id} not found")
    return str(row["project_id"])


def reattach(conn: psycopg.Connection, anchor_id: str, file_id: str, start: int, end: int) -> dict:
    """Re-anchor an existing anchor (same id) to ``[start, end)`` of a project text file, state ``ok``
    with confidence 1: a person re-attached an orphan or confirmed a fuzzy position."""
    f = _file_or_raise(conn, _project_of(conn, anchor_id), file_id)
    if not 0 <= start <= end <= len(f.text):
        raise ValueError(f"range ({start}, {end}) outside the text (length {len(f.text)})")
    rels = positions.encode(f.state, [(start, positions.AFTER), (end, positions.BEFORE)])
    return _rewrite(conn, anchor_id, f, start, end, (rels[0], rels[1]))


def reattach_from_client(conn: psycopg.Connection, anchor_id: str, file_id: str,
                         rel_start: bytes, rel_end: bytes) -> dict:
    """``reattach`` from browser Yjs RelativePositions (``ValueError`` if the server cannot place them)."""
    f = _file_or_raise(conn, _project_of(conn, anchor_id), file_id)
    start, end = positions.decode(f.state, [rel_start, rel_end])
    if start is None or end is None:
        raise ValueError("positions unknown to the server (not synced yet?)")
    start, end = min(start, end), max(start, end)
    return _rewrite(conn, anchor_id, f, start, end, (bytes(rel_start), bytes(rel_end)))


def _result(row: dict, f: _File | None, start: int | None, end: int | None, state: str,
            confidence: float, rels: tuple[bytes | None, bytes | None]) -> dict:
    return {
        "id": str(row["id"]), "file_id": f.id if f else (str(row["file_id"]) if row["file_id"] else None),
        "path": f.path if f else None, "start": start, "end": end,
        "quote": f.text[start:end] if f and start is not None else row["quote"],
        "state": state, "confidence": round(float(confidence), 3), "rel_start": rels[0], "rel_end": rels[1],
        "original_quote": row.get("original_quote"), "original_path": row.get("original_path"),
        "created_at": row.get("created_at"),
    }


def _sticky(row: dict, f: _File | None, files: _Files) -> tuple[int, int, float] | None:
    if f is None or row["rel_start"] is None or row["rel_end"] is None:
        return None
    if str(row["id"]) not in files.decoded:
        files.decode_all([row])
    start, end = files.decoded.get(str(row["id"]), (None, None))
    if start is None or end is None:
        return None
    end = max(start, end)
    # The sticky positions grow with insertions inside the range: what counts is how much of the
    # stored passage survived there, not how much text was added to it.
    now = f.text[start:end]
    return start, end, max(textquote.similarity(now, row["quote"]), textquote.retained(row["quote"], now))


def _fuzzy(row: dict, files: _Files, home: _File | None) -> tuple[_File, textquote.Match] | None:
    args = (row["quote"], row["prefix"], row["suffix"])
    if home is not None:
        found = textquote.search(home.text, *args, row["pos_hint"])
        if found is not None:
            return home, found
    best: tuple[_File, textquote.Match] | None = None
    for file_id in files.paths():
        other = files.get(file_id)
        if other is None or (home is not None and other.id == home.id):
            continue
        found = textquote.search(other.text, *args, None)
        if found is not None and (best is None or found.score > best[1].score):
            best = (other, found)
    return best


def _resolve_row(row: dict, files: _Files, retry_orphans: bool = True) -> tuple[dict, bool]:
    """The resolved anchor and whether it is good enough to refresh the stored quote and context."""
    home = files.get(row["file_id"])
    rels = (_bytes(row["rel_start"]), _bytes(row["rel_end"]))
    if row["state"] == "orphaned" and not retry_orphans:
        return _result(row, None, None, None, "orphaned", 0.0, rels), False
    sticky = _sticky(row, home, files)
    if sticky is not None and (sticky[2] >= OK_SIMILARITY or (not row["quote"] and sticky[0] == sticky[1])):
        start, end, sim = sticky
        if row["state"] == "fuzzy":
            return _result(row, home, start, end, "fuzzy", min(sim, row["confidence"]), rels), True
        return _result(row, home, start, end, "ok", sim, rels), True
    moved = _fuzzy(row, files, home)
    if moved is not None:
        f, match = moved
        conf = match.score * (1.0 if home is not None and f.id == home.id else OTHER_FILE_FACTOR)
        new_rels = positions.encode(f.state, [(match.start, positions.AFTER), (match.end, positions.BEFORE)])
        return _result(row, f, match.start, match.end, "fuzzy", conf, (new_rels[0], new_rels[1])), True
    if sticky is not None and sticky[2] >= WEAK_SIMILARITY:
        return _result(row, home, sticky[0], sticky[1], "fuzzy", sticky[2], rels), False
    return _result(row, None, None, None, "orphaned", 0.0, rels), False


def _bytes(value) -> bytes | None:
    return bytes(value) if value is not None else None


def _store(conn: psycopg.Connection, row: dict, res: dict, refresh: bool, files: _Files) -> None:
    """Persist state/confidence; after a good resolve also the refreshed quote, context and positions."""
    if not refresh:
        if (row["state"], round(float(row["confidence"]), 3)) != (res["state"], res["confidence"]):
            conn.execute("UPDATE anchors SET state = %s, confidence = %s, updated_at = now() WHERE id = %s",
                         (res["state"], res["confidence"], row["id"]))
        return
    f = files.get(res["file_id"])
    prefix, suffix = textquote.context(f.text, res["start"], res["end"])
    new = (res["file_id"], res["rel_start"], res["rel_end"], res["quote"], prefix, suffix, res["start"],
           res["state"], res["confidence"])
    old = (str(row["file_id"]) if row["file_id"] else None, _bytes(row["rel_start"]), _bytes(row["rel_end"]),
           row["quote"], row["prefix"], row["suffix"], row["pos_hint"], row["state"],
           round(float(row["confidence"]), 3))
    if new != old:
        conn.execute(
            "UPDATE anchors SET file_id = %s, rel_start = %s, rel_end = %s, quote = %s, prefix = %s, "
            "suffix = %s, pos_hint = %s, state = %s, confidence = %s, updated_at = now() WHERE id = %s",
            (*new, row["id"]),
        )


_SELECT = "SELECT * FROM anchors WHERE "


def resolve(conn: psycopg.Connection, anchor_id: str) -> dict:
    """Resolve one anchor (``LookupError`` if it does not exist)."""
    row = conn.execute(_SELECT + "id = %s", (anchor_id,)).fetchone()
    if row is None:
        raise LookupError(f"anchor {anchor_id} not found")
    files = _Files(conn, row["project_id"])
    res, refresh = _resolve_row(row, files)
    _store(conn, row, res, refresh, files)
    return res


def resolve_many(conn: psycopg.Connection, project_id: str, file_id: str | None = None,
                 retry_orphans: bool = False, anchor_ids: list[str] | None = None) -> dict[str, dict]:
    """Resolve the project's anchors (optionally those of one file, or only ``anchor_ids``: a list of
    claims need not decode every comment's anchor); orphans are not searched again unless
    ``retry_orphans`` (``reanchor_project`` does that)."""
    sql, params = _SELECT + "project_id = %s", [project_id]
    if file_id is not None:
        sql, params = sql + " AND file_id = %s", [*params, file_id]
    if anchor_ids is not None:
        sql, params = sql + " AND id = ANY(%s::uuid[])", [*params, list(anchor_ids)]
    rows = conn.execute(sql, params).fetchall()
    files = _Files(conn, project_id)
    files.decode_all([r for r in rows if r["state"] != "orphaned" or retry_orphans])
    out: dict[str, dict] = {}
    for row in rows:
        res, refresh = _resolve_row(row, files, retry_orphans)
        _store(conn, row, res, refresh, files)
        out[res["id"]] = res
    return out


def reanchor_project(conn: psycopg.Connection, project_id: str) -> dict:
    """Full pass after external changes (git push, restore): counts per state plus ``moved``."""
    before = {str(r["id"]): r["file_id"] for r in
              conn.execute("SELECT id, file_id FROM anchors WHERE project_id = %s", (project_id,)).fetchall()}
    resolved = resolve_many(conn, project_id, retry_orphans=True)
    counts = {"ok": 0, "fuzzy": 0, "orphaned": 0, "moved": 0}
    for anchor_id, res in resolved.items():
        counts[res["state"]] += 1
        old_file = before.get(anchor_id)
        if res["file_id"] and str(old_file) != res["file_id"]:
            counts["moved"] += 1
    return counts


def _b64(value: bytes | None) -> str | None:
    return base64.b64encode(value).decode("ascii") if value is not None else None


def to_json(resolved: dict) -> dict:
    """The API shape used in every comment, claim and suggestion."""
    keys = ("id", "file_id", "path", "start", "end", "quote", "state", "confidence", "original_quote",
            "original_path")
    created = resolved.get("created_at")
    return {k: resolved.get(k) for k in keys} | {
        "created_at": created.isoformat() if created else None,
        "rel_start": _b64(resolved["rel_start"]), "rel_end": _b64(resolved["rel_end"])}
