"""Guard: an anchor whose text is gone everywhere is reported as orphaned (with its old quote)."""
# ruff: noqa: F811

from db_fixtures import temp_db  # noqa: F401
from ydocs_helpers import EDITOR, new_project, new_text_file

from sqa_papers import anchors, db
from sqa_papers.ydocs import service

TEXT = "Kept sentence one.\nThis claim about benchmark saturation will be deleted.\nKept two.\n"
QUOTE = "This claim about benchmark saturation will be deleted."


def test_deleted_text_orphans_the_anchor_and_reanchor_counts_it(temp_db):
    project = new_project()
    pid = str(project["id"])
    file_id = new_text_file(project, TEXT)
    start = TEXT.index(QUOTE)
    with db.connection() as conn:
        gone = anchors.create(conn, pid, file_id, start, start + len(QUOTE))
        kept = anchors.create(conn, pid, file_id, 0, len("Kept sentence one."))
        service.replace_text(conn, file_id, TEXT.replace(QUOTE + "\n", ""), EDITOR)
        counts = anchors.reanchor_project(conn, pid)
        res = anchors.to_json(anchors.resolve(conn, gone))
        many = anchors.resolve_many(conn, pid, file_id)
    assert counts == {"ok": 1, "fuzzy": 0, "orphaned": 1, "moved": 0}
    assert res["state"] == "orphaned" and res["start"] is None and res["quote"] == QUOTE
    assert res["confidence"] == 0.0 and res["file_id"] == file_id
    assert many[kept]["state"] == "ok" and many[gone]["state"] == "orphaned"


def test_restored_text_brings_an_orphan_back(temp_db):
    project = new_project()
    pid = str(project["id"])
    file_id = new_text_file(project, TEXT)
    start = TEXT.index(QUOTE)
    with db.connection() as conn:
        anchor_id = anchors.create(conn, pid, file_id, start, start + len(QUOTE))
        service.replace_text(conn, file_id, TEXT.replace(QUOTE + "\n", ""), EDITOR)
        assert anchors.resolve(conn, anchor_id)["state"] == "orphaned"
        service.replace_text(conn, file_id, TEXT, EDITOR)  # e.g. a history restore
        assert anchors.reanchor_project(conn, pid)["fuzzy"] == 1
