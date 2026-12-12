"""Guard: an anchor stays on its passage when text is inserted inside it, however long — a quotation
dropped into a claimed sentence, a person typing a clause, an agent edit. The sticky positions grow
with the passage; judging the grown range by its plain similarity to the old quote orphaned it
(a 400-character quotation in a 60-character sentence), and a rewritten passage must still not pass."""
# ruff: noqa: F811

from db_fixtures import temp_db  # noqa: F401
from ydocs_helpers import EDITOR, new_project, new_text_file

from sqa_papers import anchors, db
from sqa_papers.ydocs import Actor, service, store, textquote
from sqa_papers.ydocs.text import apply_edits, capture, load_doc

SENTENCE = "Attention replaces recurrence~\\cite{vaswani2017}."
TEXT = f"\\begin{{document}}\n{SENTENCE}\nNext sentence.\n\\end{{document}}\n"
QUOTATION = " ``" + " ".join(["Multi-head attention runs several attention layers in parallel."] * 6) + "''"


def _claimed(conn, project, file_id) -> str:
    start = TEXT.index(SENTENCE)
    return anchors.create(conn, str(project["id"]), file_id, start, start + len(SENTENCE))


def test_a_long_quotation_inserted_by_the_server_keeps_the_anchor_and_grows_it(temp_db):
    project = new_project()
    file_id = new_text_file(project, TEXT)
    at = TEXT.index("~\\cite")
    with db.connection() as conn:
        anchor_id = _claimed(conn, project, file_id)
        service.apply_edits(conn, file_id, [(at, at, QUOTATION)], EDITOR)
        res = anchors.resolve(conn, anchor_id)
    grown = SENTENCE.replace("~\\cite", QUOTATION + "~\\cite")
    assert len(QUOTATION) > 5 * len(SENTENCE)
    assert (res["state"], res["confidence"], res["quote"]) == ("ok", 1.0, grown)


def test_a_long_insertion_from_a_browser_keeps_the_anchor_in_a_project_pass(temp_db):
    project = new_project()
    file_id = new_text_file(project, TEXT)
    at = TEXT.index(" recurrence")
    with db.connection() as conn:
        anchor_id = _claimed(conn, project, file_id)
        browser, btext = load_doc(store.load_state(conn, file_id))
    update = capture(browser, lambda: apply_edits(btext, [(at, at, QUOTATION)]))
    with db.connection() as conn:
        store.append(conn, file_id, update, Actor("user"))
        res = anchors.resolve_many(conn, str(project["id"]), file_id)[anchor_id]
    assert res["state"] == "ok"
    assert res["quote"] == SENTENCE.replace(" recurrence", QUOTATION + " recurrence")


def test_a_rewritten_passage_is_not_taken_for_a_grown_one():
    assert textquote.retained(SENTENCE, SENTENCE.replace("~", QUOTATION + "~")) == 1.0
    assert textquote.retained(SENTENCE, "Something else entirely about convolutions.") < 0.6
    assert textquote.retained("", "anything") == 1.0
