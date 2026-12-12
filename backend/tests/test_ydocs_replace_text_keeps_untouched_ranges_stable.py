"""Guard: server-side writes are minimal diffs, so text they do not touch keeps its identity."""
# ruff: noqa: F811  (pytest fixtures are imported from db_fixtures and used as arguments)

from db_fixtures import temp_db  # noqa: F401
from ydocs_helpers import EDITOR, new_project, new_text_file, read

from sqa_papers import db
from sqa_papers.ydocs import positions, service, store


def test_a_replace_keeps_positions_in_untouched_text(temp_db):
    project = new_project()
    original = "\\section{Intro}\nTransformers dominate NLP. Größere Modelle helfen.\n"
    file_id = new_text_file(project, original)
    word = original.index("dominate")
    with db.connection() as conn:
        rels = positions.encode(store.load_state(conn, file_id),
                                [(word, positions.AFTER), (word + 8, positions.BEFORE)])
        target = "\\section{Introduction}\nLarge transformers dominate NLP today. Größere Modelle helfen.\n"
        assert service.replace_text(conn, file_id, target, EDITOR) is not None
        start, end = positions.decode(store.load_state(conn, file_id), rels)
    assert read(file_id) == target
    assert target[start:end] == "dominate"


def test_an_unchanged_replace_writes_nothing(temp_db):
    file_id = new_text_file(new_project(), "same text")
    with db.connection() as conn:
        assert service.replace_text(conn, file_id, "same text", EDITOR) is None


def test_diff_edits_touch_only_what_changed():
    edits = service.diff_edits("alpha beta gamma", "alpha BETA gamma")
    assert edits == [(6, 10, "BETA")]
