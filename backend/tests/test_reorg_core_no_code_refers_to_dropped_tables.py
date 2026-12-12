"""Guard (REORG §2, migration 010): the pre-project structures are gone — no code in the package
names collections, collection editors/papers, paper requests, project collections, the
``collection_id`` columns of chats/reports or ``papers.confidential`` (confidential lives on
``project_papers``), and the migrated schema no longer has them."""

from __future__ import annotations

import re
from pathlib import Path

import sqa_papers

PACKAGE = Path(sqa_papers.__file__).parent
DROPPED = re.compile(
    r"\bcollection_(?:editors|papers|id)\b"
    r"|\bproject_collections\b"
    r"|\bpaper_requests\b"
    r"|(?<!from )\b[Cc]ollections\b(?!\.abc)"  # the table, not the stdlib module (``from collections``)
    r"|\bpapers\.confidential\b",
)
TABLES = ("collections", "collection_editors", "collection_papers", "paper_requests", "project_collections")


def _sources():
    for path in sorted(PACKAGE.rglob("*")):
        if path.suffix not in {".py", ".sql"} or "__pycache__" in path.parts:
            continue
        if path.parent.name == "migrations" and path.name < "011":
            continue  # history: 002–009 created and converted them, 010 drops them
        yield path


def test_no_package_source_names_a_dropped_table_or_column():
    hits = []
    for path in _sources():
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if DROPPED.search(line):
                hits.append(f"{path.relative_to(PACKAGE)}:{no}: {line.strip()}")
    assert hits == []


def test_the_migrated_schema_has_none_of_them(migrated_db):
    with migrated_db.connection() as conn:
        tables = {r["table_name"] for r in conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema() "
            "AND table_name = ANY(%s)", (list(TABLES),))}
        columns = {(r["table_name"], r["column_name"]) for r in conn.execute(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND ((table_name IN ('chats', 'reports') "
            "AND column_name = 'collection_id') "
            "OR (table_name = 'papers' AND column_name = 'confidential'))")}
    assert tables == set() and columns == set()
