"""Guard (ADR 8 §2): every table whose foreign keys reach ``projects`` in the live catalogue is either in
the archive's table list or excluded with a reason (``projects/archive/tables.py``), so a new migration
cannot silently fall out of a project export. The exported tables come parents first."""
# ruff: noqa: F811

from db_fixtures import temp_db  # noqa: F401

from sqa_papers import db
from sqa_papers.projects.archive.catalogue import describe, reaching
from sqa_papers.projects.archive.tables import EXCLUDED, ROOT, TABLES


def test_every_project_table_is_exported_or_excluded_with_a_reason(temp_db):
    exported = [t.name for t in TABLES]
    assert len(exported) == len(set(exported)) and not set(exported) & set(EXCLUDED)
    assert all(reason.strip() for reason in EXCLUDED.values())
    with db.connection() as conn:
        scoped = reaching(conn, ROOT)
    assert scoped - set(exported) - set(EXCLUDED) == set(), "add these tables to tables.py (or exclude them)"
    assert (set(exported) | set(EXCLUDED)) - scoped == set(), "tables.py names tables that no longer exist"


def test_exported_tables_come_after_the_tables_they_reference(temp_db):
    order = {t.name: n for n, t in enumerate(TABLES)}
    with db.connection() as conn:
        for spec in TABLES:
            info = describe(conn, spec.name)
            for column, ref in info.fks.items():
                if ref in order and column not in spec.deferred:
                    assert order[ref] < order[spec.name], f"{spec.name}.{column} → {ref}: defer it or reorder"
