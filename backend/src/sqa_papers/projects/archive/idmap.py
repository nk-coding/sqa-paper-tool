"""One map from every old id of an archive to its new id (ADR 8 §2), and the rewriting of ids wherever
they appear: foreign keys, ``uuid[]``, strings inside ``jsonb`` and text.

A reference the map does not explain goes nowhere: an unknown id in an id column becomes NULL, a whole
JSON string that is an unknown id becomes ``null`` and an unknown id inside a longer JSON string the nil
UUID. Free text keeps unknown ids (they name nothing the code follows)."""

from __future__ import annotations

import bisect
import re

from .reading import Refused

UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
NIL = "00000000-0000-0000-0000-000000000000"


class IdMap:
    def __init__(self) -> None:
        self.tables: dict[str, dict] = {}
        self.uuids: dict[str, str] = {}   # every uuid of every table (and matched people)
        self._sorted: dict[str, tuple[list, list]] = {}

    def add(self, table: str, old, new) -> None:
        if isinstance(old, str):
            old = old.lower()
            if old in self.uuids:
                raise Refused(f"the archive uses the id {old} twice")
            self.uuids[old] = new
        self.tables.setdefault(table, {})[old] = new
        self._sorted.pop(table, None)

    def discard(self, table: str, old) -> None:
        """A row the import dropped: nothing may point at it."""
        old = old.lower() if isinstance(old, str) else old
        self.tables.get(table, {}).pop(old, None)
        if isinstance(old, str):
            self.uuids.pop(old, None)
        self._sorted.pop(table, None)

    def get(self, table: str, old):
        if old is None:
            return None
        return self.tables.get(table, {}).get(old.lower() if isinstance(old, str) else old)

    def any(self, old: str) -> str | None:
        return self.uuids.get(old.lower()) if isinstance(old, str) else None

    def monotone(self, table: str, value) -> int:
        """A position in ``table``'s ordered keys (an edit-log position): the new key of the newest old
        key at or before ``value``; before every key, one less than the first new key (0 when empty)."""
        if table not in self._sorted:
            pairs = sorted(self.tables.get(table, {}).items())
            self._sorted[table] = ([p[0] for p in pairs], [p[1] for p in pairs])
        olds, news = self._sorted[table]
        if not isinstance(value, int) or not olds:
            return 0
        i = bisect.bisect_right(olds, value)
        return news[i - 1] if i else max(news[0] - 1, 0)

    def inverse(self) -> dict[str, str]:
        return {new: old for old, new in self.uuids.items()}

    # ── strings ──────────────────────────────────────────────────────────────────────────────────

    def text(self, value: str) -> str:
        """Known ids inside free text become their new ids; the rest stays."""
        if "-" not in value:
            return value
        return UUID_RE.sub(lambda m: self.uuids.get(m.group().lower(), m.group()), value)

    def json_string(self, value: str) -> str | None:
        if "-" not in value:
            return value
        if UUID_RE.fullmatch(value):
            return self.uuids.get(value.lower())
        return UUID_RE.sub(lambda m: self.uuids.get(m.group().lower(), NIL), value)

    def json(self, value):
        if isinstance(value, str):
            return self.json_string(value)
        if isinstance(value, list):
            return [self.json(v) for v in value]
        if isinstance(value, dict):
            return {(self.json_string(k) or NIL): self.json(v) for k, v in value.items()}
        return value


def rename(value: str, names: dict[str, str]) -> str:
    """Every id inside ``value`` that ``names`` knows replaced (e.g. new ids back to the archive's)."""
    return UUID_RE.sub(lambda m: names.get(m.group().lower(), m.group()), value)
