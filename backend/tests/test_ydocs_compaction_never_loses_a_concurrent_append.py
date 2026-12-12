"""Guard: compacting the update log into a snapshot keeps every update, also under concurrency."""
# ruff: noqa: F811

import psycopg
from db_fixtures import temp_db  # noqa: F401
from psycopg.rows import dict_row
from ydocs_helpers import EDITOR, new_project, new_text_file, read

from sqa_papers import db
from sqa_papers.ydocs import service, store


def _count(file_id: str) -> int:
    with db.connection() as conn:
        return store.pending_count(conn, file_id)


def test_compaction_skips_while_an_append_is_uncommitted(temp_db):
    file_id = new_text_file(new_project(), "0")
    for i in range(1, 6):
        with db.connection() as conn:
            service.apply_edits(conn, file_id, [(0, 0, str(i))], EDITOR)

    with psycopg.connect(temp_db, row_factory=dict_row) as slow:  # an append still in flight
        service.apply_edits(slow, file_id, [(0, 0, "S")], EDITOR)
        with db.connection() as conn:
            assert store.compact(conn, file_id) is False
        slow.commit()

    with db.connection() as conn:
        assert store.compact(conn, file_id) is True
    assert _count(file_id) == 0
    assert read(file_id) == "S543210"
    with db.connection() as conn:
        service.apply_edits(conn, file_id, [(7, 7, "!")], EDITOR)
    assert read(file_id) == "S543210!"


def test_appends_compact_automatically_past_the_threshold(temp_db, monkeypatch):
    monkeypatch.setattr(store, "COMPACT_AFTER", 5)
    file_id = new_text_file(new_project(), "")
    for i in range(12):
        with db.connection() as conn:
            service.apply_edits(conn, file_id, [(i, i, "x")], EDITOR)
    assert _count(file_id) <= 5
    assert read(file_id) == "x" * 12
