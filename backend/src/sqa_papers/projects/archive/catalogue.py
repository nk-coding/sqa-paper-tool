"""The live schema as the archive needs it: columns with their types, primary key, foreign keys and the
key's sequence, read from the Postgres catalogue (so a migration needs no change here)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Column:
    name: str
    udt: str          # ``uuid``, ``_uuid`` (uuid[]), ``jsonb``, ``text``, ``int8``, ``vector``, …
    not_null: bool
    generated: bool


@dataclass
class TableInfo:
    name: str
    columns: dict[str, Column]
    pk: tuple[str, ...]
    fks: dict[str, str]               # column → referenced table
    sequence: str | None = None       # of a single bigint key
    stored: list[str] = field(default_factory=list)  # columns written and read (not generated)


_COLUMNS = """
SELECT a.attname AS name, t.typname AS udt, a.attnotnull AS not_null, a.attgenerated <> '' AS generated
FROM pg_attribute a JOIN pg_type t ON t.oid = a.atttypid
WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped ORDER BY a.attnum
"""
_PK = """
SELECT a.attname FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
WHERE i.indrelid = %s::regclass AND i.indisprimary ORDER BY array_position(i.indkey, a.attnum)
"""
_FKS = """
SELECT a.attname AS col, c.confrelid::regclass::text AS ref, cardinality(c.conkey) AS n
FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
WHERE c.contype = 'f' AND c.conrelid = %s::regclass
"""
_EDGES = """
SELECT DISTINCT c.conrelid::regclass::text AS src, c.confrelid::regclass::text AS dst
FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace
WHERE c.contype = 'f' AND n.nspname = 'public'
"""


def describe(conn, table: str) -> TableInfo:
    cols = {r["name"]: Column(r["name"], r["udt"], r["not_null"], r["generated"])
            for r in conn.execute(_COLUMNS, (table,)).fetchall()}
    pk = tuple(r["attname"] for r in conn.execute(_PK, (table,)).fetchall())
    fks = {}
    for r in conn.execute(_FKS, (table,)).fetchall():
        if r["n"] != 1:
            raise RuntimeError(f"{table}: composite foreign keys are not supported by the archive")
        fks[r["col"]] = r["ref"]
    sequence = None
    if len(pk) == 1 and cols[pk[0]].udt == "int8":
        sequence = conn.execute("SELECT pg_get_serial_sequence(%s, %s) AS s", (table, pk[0])).fetchone()["s"]
    info = TableInfo(table, cols, pk, fks, sequence)
    info.stored = [c.name for c in cols.values() if not c.generated]
    return info


def reaching(conn, root: str) -> set[str]:
    """Every table with a chain of foreign keys to ``root`` (``root`` itself left out)."""
    edges = conn.execute(_EDGES).fetchall()
    found, frontier = set(), {root}
    while frontier:
        nxt = {e["src"] for e in edges if e["dst"] in frontier and e["src"] not in found and e["src"] != root}
        found |= nxt
        frontier = nxt
    return found


def latest_migration(conn) -> str | None:
    row = conn.execute("SELECT max(name) AS m FROM schema_migrations").fetchone()
    return row["m"] if row else None
