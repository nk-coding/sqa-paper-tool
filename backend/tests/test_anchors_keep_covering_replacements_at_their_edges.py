"""Guard: a replacement at the edge of an anchored span stays inside the span (docs/develop/anchors.md,
"Edits at an anchor's edge"). Server edits (agent ``edit_project_file``, search & replace, accepted
suggestions) go through ``ydocs.service.apply_edits``; the browser's twin is ``replaceInText.ts``
(vitest ``anchorsKeepCoveringReplacementsAtTheirEdges.test.ts``)."""
# ruff: noqa: F811

import shutil

import pytest
from db_fixtures import temp_db  # noqa: F401
from test_anchors_relative_positions_match_yjs import YJS, _run_node
from ydocs_helpers import EDITOR, new_project, new_text_file

from sqa_papers import anchors, db
from sqa_papers.ydocs import positions, service, store
from sqa_papers.ydocs.text import load_doc

TEXT = "Prior work. We reach 70.2 on X. Next sentence.\n"
CLAIM = "We reach 70.2 on X"


def _replaced(find: str, by: str, quote: str = CLAIM) -> dict:
    project = new_project()
    file_id = new_text_file(project, TEXT)
    start, at = TEXT.index(quote), TEXT.index(find)
    with db.connection() as conn:
        anchor_id = anchors.create(conn, str(project["id"]), file_id, start, start + len(quote))
        service.apply_edits(conn, file_id, [(at, at + len(find), by)], EDITOR)
        return anchors.resolve(conn, anchor_id)


@pytest.mark.parametrize(("quote", "find", "by", "expected"), [
    ("We reach 70.2", "70.2", "70", "We reach 70"),
    ("We reach 70.2", "70.2", "68.5", "We reach 68.5"),
    (CLAIM, "X", "Z", "We reach 70.2 on Z"),
    (CLAIM, "on X", "on Y", "We reach 70.2 on Y"),
])
def test_a_replacement_ending_where_the_anchor_ends_keeps_the_end(temp_db, quote, find, by, expected):
    res = _replaced(find, by, quote)
    assert (res["state"], res["quote"]) == ("ok", expected)


@pytest.mark.parametrize(("find", "by", "expected"), [
    ("We reach", "We get", "We get 70.2 on X"),
    (". We", ". We", CLAIM),
    ("We", "Our results", "Our results reach 70.2 on X"),
    ("We", "we", "we reach 70.2 on X"),
])
def test_replacing_the_first_word_keeps_the_start_before_it(temp_db, find, by, expected):
    res = _replaced(find, by)
    assert (res["state"], res["quote"]) == ("ok", expected)


def test_replacing_the_whole_anchored_text_covers_the_new_text(temp_db):
    res = _replaced(CLAIM, "We now reach 71.0 on X and Y")
    assert res["quote"] == "We now reach 71.0 on X and Y"


@pytest.mark.skipif(shutil.which("node") is None or not YJS.exists(), reason="node or yjs missing")
def test_browsers_place_the_anchor_on_the_same_range_after_a_server_replacement(temp_db):
    project = new_project()
    file_id = new_text_file(project, TEXT)
    start = TEXT.index(CLAIM)
    with db.connection() as conn:
        rels = positions.encode(store.load_state(conn, file_id),
                                [(start, positions.AFTER), (start + len(CLAIM), positions.BEFORE)])
        service.apply_edits(conn, file_id, [(start, start + 2, "Our results"),
                                            (TEXT.index("X."), TEXT.index("X.") + 1, "Z")], EDITOR)
        update = store.load_state(conn, file_id)
    ours = positions.decode(update, rels)
    assert _run_node(update, rels)["theirs"] == ours
    text = str(load_doc(update)[1])
    assert text[ours[0]:ours[1]] == "Our results reach 70.2 on Z"
