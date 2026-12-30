"""Guard for the speed of a project delete. ``DELETE FROM projects`` cascades, and for every deleted row
Postgres looks up the rows that reference it. A foreign key without an index makes each of these lookups
read the whole table: ``items.parent_id`` had none, so a project with 25,000 items needed 25,000 scans of
``items`` (over 20 minutes) while its locks stalled everyone (docs/develop/data-model.md, "Deleting a
project"). Every foreign key into a table that the cascade reaches therefore needs an index that starts
with its columns; a partial one counts only if it leaves out nothing but NULLs."""

# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)
from __future__ import annotations

from db_fixtures import temp_db  # noqa: F401

from sqa_papers import db

_FOREIGN_KEYS = """
SELECT c.conrelid::regclass::text AS child, c.confrelid::regclass::text AS parent,
       c.confdeltype = 'c' AS cascades,
       ARRAY(SELECT a.attname::text FROM unnest(c.conkey) WITH ORDINALITY k(num, ord)
               JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.num ORDER BY k.ord) AS columns
  FROM pg_constraint c WHERE c.contype = 'f' AND c.connamespace = 'public'::regnamespace"""

_INDEXES = """
SELECT i.indrelid::regclass::text AS child, pg_get_expr(i.indpred, i.indrelid) AS predicate,
       ARRAY(SELECT a.attname::text FROM unnest(i.indkey::int2[]) WITH ORDINALITY k(num, ord)
               LEFT JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.num
              WHERE k.ord <= i.indnkeyatts ORDER BY k.ord) AS columns
  FROM pg_index i JOIN pg_am am ON am.oid = (SELECT relam FROM pg_class WHERE oid = i.indexrelid)
 WHERE i.indisvalid AND am.amname = 'btree'"""


def _reached_by_the_cascade(keys: list[dict]) -> set[str]:
    reached = {"projects"}
    while more := {k["child"] for k in keys if k["cascades"] and k["parent"] in reached} - reached:
        reached |= more
    return reached


def _serves(index: dict, key: dict) -> bool:
    size = len(key["columns"])
    if index["child"] != key["child"] or set(index["columns"][:size]) != set(key["columns"]):
        return False
    return index["predicate"] in (None, *(f"({c} IS NOT NULL)" for c in key["columns"]))


def test_every_foreign_key_a_project_delete_follows_has_an_index(temp_db):
    with db.connection() as conn:
        keys = conn.execute(_FOREIGN_KEYS).fetchall()
        indexes = conn.execute(_INDEXES).fetchall()
    reached = _reached_by_the_cascade(keys)
    assert {"items", "chunks", "claims", "comments"} <= reached
    missing = sorted(f"{k['child']} ({', '.join(k['columns'])}) → {k['parent']}" for k in keys
                     if k["parent"] in reached and not any(_serves(i, k) for i in indexes))
    assert not missing, "foreign keys without an index:\n" + "\n".join(missing)
