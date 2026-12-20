"""Rewriting one table's rows for the import (ADR 8 §2): new keys, every id through the map, people by
the import's plan, blobs only when the archive carries them. A row whose required reference the archive
does not explain is dropped (``None``)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from ...housekeeping import BLOB_REFERENCES
from .catalogue import TableInfo
from .hooks import HOOKS
from .idmap import IdMap
from .reading import Refused
from .tables import MONOTONE, NAME_COLUMNS, NEVER, OWNER_COLUMNS, ROOT, Table

_NEVER_TABLES = {"api_tokens", "project_share_links"}
_BLOBS = set(BLOB_REFERENCES)
_BY_TYPE = {"uuid": ("uuid", None), "_uuid": ("uuid_list", None), "jsonb": ("json", None),
            "json": ("json", None), "text": ("text", None), "vector": ("vector", None)}


@dataclass
class Plan:
    """How each stored column of one table is rewritten (worked out once per table)."""
    info: TableInfo
    spec: Table
    kinds: dict[str, tuple[str, str | None]] = field(default_factory=dict)
    key: str | None = None   # the single generated key column (uuid or bigint), if any


def plan(info: TableInfo, spec: Table) -> Plan:
    out = Plan(info, spec)
    refs = dict(spec.refs)
    if len(info.pk) == 1 and info.pk[0] not in info.fks:
        out.key = info.pk[0]
    for name in info.stored:
        out.kinds[name] = _kind(info, spec, name, refs)
    return out


def _kind(info: TableInfo, spec: Table, name: str, refs: dict) -> tuple[str, str | None]:
    col = info.columns[name]
    ref = info.fks.get(name) or refs.get(name)
    if name in spec.deferred:
        return "deferred", ref
    if ref in _NEVER_TABLES or ref == NEVER:
        return "never", None
    if ref == "users":
        return ("users" if col.udt == "uuid" else "user_list"), None
    if ref == ROOT:
        return "project", None
    if ref == MONOTONE:
        return "monotone", MONOTONE[:-1]
    if ref:
        return ("ref" if not col.udt.startswith("_") else "ref_list"), ref
    if (info.name, name) in _BLOBS:
        return "blob", None
    return _BY_TYPE.get(col.udt, ("plain", None))


class Rewriter:
    def __init__(self, ids: IdMap, people, project_id: str, blobs: set[str], keep_vectors: bool):
        self.ids, self.people, self.project_id = ids, people, project_id
        self.blobs, self.keep_vectors = blobs, keep_vectors
        self.deferred: list[tuple[str, str, object, str, object]] = []  # table, column, key, ref, old

    def keys(self, p: Plan, rows: list[dict], allocate) -> None:
        """New keys for the rows' key column (``allocate(n)`` gives n bigint keys in order)."""
        if p.key is None:
            return
        name, table = p.key, p.info.name
        if p.info.columns[name].udt == "uuid":
            for row in rows:
                self.ids.add(table, _uuid(row.get(name), table), str(uuid.uuid4()))
            return
        olds = sorted({_int(row.get(name), table) for row in rows})
        for old, new in zip(olds, allocate(len(olds)), strict=True):
            self.ids.add(table, old, new)

    def row(self, p: Plan, row: dict) -> dict | None:
        hook = HOOKS.get(p.info.name)
        kept = hook(row, self.people) if hook else row
        if kept is None:
            if p.key is not None:
                self.ids.discard(p.info.name, _key_of(row.get(p.key)))
            return None
        row = kept
        unknown = set(row) - set(p.info.columns)
        if unknown:
            raise Refused(f"{p.info.name} has columns this instance does not know: "
                          + ", ".join(sorted(unknown)))
        out, names = {}, {}
        for name, value in row.items():
            if name not in p.kinds:
                continue  # generated columns are computed again
            new = self._value(p, name, value, row, names)
            if new is None and value is not None and p.info.columns[name].not_null:
                if p.key is not None:
                    self.ids.discard(p.info.name, _key_of(row.get(p.key)))
                return None
            out[name] = new
        for column, text in names.items():
            out[column] = out.get(column) or text
        return out

    def _value(self, p: Plan, name: str, value, row: dict, names: dict):
        if value is None:
            return None
        kind, ref = p.kinds[name]
        if name == p.key:
            return self.ids.get(p.info.name, value)
        match kind:
            case "project":
                return self.project_id
            case "never":
                return None
            case "users":
                return self._person(p.info.name, name, value, names)
            case "user_list":
                return [m for v in _list(value) if (m := self.people.map(v))]
            case "ref":
                return self.ids.get(ref, value)
            case "ref_list":
                return [m for v in _list(value) if (m := self.ids.get(ref, v)) is not None]
            case "monotone":
                return self.ids.monotone(ref, value)
            case "deferred":
                key = self.ids.get(p.info.name, row.get(p.key)) if p.key else None
                self.deferred.append((p.info.name, name, key, ref, value))
                return None
            case "blob":
                return value if value in self.blobs else None
            case "uuid":
                return self.ids.any(value)
            case "uuid_list":
                return [m for v in _list(value) if (m := self.ids.any(v))]
            case "json":
                return self.ids.json(value)
            case "text":
                return self.ids.text(value) if isinstance(value, str) else value
            case "vector":
                return value if self.keep_vectors else None
        return value

    def _person(self, table: str, column: str, value, names: dict):
        mapped = self.people.map(value)
        if mapped:
            return mapped
        if (table, column) in OWNER_COLUMNS:
            return self.people.importer
        if target := NAME_COLUMNS.get((table, column)):
            person = self.people.person(value)
            if person:
                names[target] = person.get("display_name") or person.get("username")
        return None


def _key_of(value):
    return str(value).lower() if isinstance(value, str) else value


def _list(value) -> list:
    return value if isinstance(value, list) else []


def _uuid(value, table: str) -> str:
    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        raise Refused(f"{table} has a key that is not an id") from None


def _int(value, table: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise Refused(f"{table} has a key that is not a number")
    return value
