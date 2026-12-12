"""Guard: ``apply_edits`` applies offset edits in one update and refuses when the text moved on."""
# ruff: noqa: F811

import pytest
from db_fixtures import temp_db  # noqa: F401
from ydocs_helpers import EDITOR, new_project, new_text_file, read

from sqa_papers import db
from sqa_papers.ydocs import service


def test_edits_apply_and_a_stale_expectation_raises(temp_db):
    project = new_project()
    file_id = new_text_file(project, "Hallo Welt, schöne Welt")
    with db.connection() as conn:
        service.apply_edits(conn, file_id, [(0, 5, "Hello"), (12, 18, "schöne neue")], EDITOR,
                            expect={0: "Hallo", 12: "schöne"})
    assert read(file_id) == "Hello Welt, schöne neue Welt"
    with pytest.raises(ValueError), db.connection() as conn:
        service.apply_edits(conn, file_id, [(0, 5, "Hi")], EDITOR, expect={0: "Hallo"})
    with pytest.raises(ValueError), db.connection() as conn:
        service.apply_edits(conn, file_id, [(0, 6, "x"), (3, 8, "y")], EDITOR)
    assert read(file_id) == "Hello Welt, schöne neue Welt"


def test_every_write_marks_the_project_dirty_and_raises_the_max_id(temp_db):
    project = new_project()
    file_id = new_text_file(project, "a")
    with db.connection() as conn:
        before = service.max_update_id(conn, str(project["id"]))
        new_id = service.apply_edits(conn, file_id, [(1, 1, "b")], EDITOR)
        row = conn.execute("SELECT dirty_at FROM projects WHERE id = %s", (project["id"],)).fetchone()
        assert new_id > before
        assert service.max_update_id(conn, str(project["id"])) == new_id
        assert row["dirty_at"] is not None
