"""Migrations are numbered files applied in order; the core schema comes first."""

from sqa_papers import db


def test_migration_files_are_numbered_and_unique():
    files = db.migration_files()
    names = [f.name for f in files]
    assert names and names[0].startswith("001_")
    numbers = [n[:3] for n in names]
    assert len(numbers) == len(set(numbers)), f"duplicate migration numbers: {names}"
    assert names == sorted(names)
