"""Guard: an anchor follows its text when someone edits before it (server or browser edit)."""
# ruff: noqa: F811

from db_fixtures import temp_db  # noqa: F401
from ydocs_helpers import EDITOR, new_project, new_text_file

from sqa_papers import anchors, db
from sqa_papers.ydocs import Actor, positions, service, store
from sqa_papers.ydocs.text import apply_edits, capture, load_doc

TEXT = "Einleitung.\nLarge models memorise rare facts \\cite{a}.\nSchluss.\n"
QUOTE = "Large models memorise rare facts"


def test_an_anchor_follows_server_and_browser_edits_before_it(temp_db):
    project = new_project()
    file_id = new_text_file(project, TEXT)
    pid = str(project["id"])
    with db.connection() as conn:
        anchor_id = anchors.create(conn, pid, file_id, TEXT.index(QUOTE), TEXT.index(QUOTE) + len(QUOTE))
        service.apply_edits(conn, file_id, [(0, 0, "Über diese Arbeit: ")], EDITOR)
        state = store.load_state(conn, file_id)
    browser, btext = load_doc(state)
    update = capture(browser, lambda: apply_edits(btext, [(0, 0, "% Kommentar\n")]))
    with db.connection() as conn:
        store.append(conn, file_id, update, Actor("user"))
        res = anchors.resolve(conn, anchor_id)
        text = service.read_text(conn, file_id)
    assert res["state"] == "ok" and res["confidence"] == 1.0
    assert text[res["start"]:res["end"]] == QUOTE == res["quote"]
    assert res["start"] == text.index(QUOTE)


def test_an_edit_inside_keeps_the_anchor_and_refreshes_its_quote(temp_db):
    project = new_project()
    file_id = new_text_file(project, TEXT)
    pid = str(project["id"])
    with db.connection() as conn:
        anchor_id = anchors.create(conn, pid, file_id, TEXT.index(QUOTE), TEXT.index(QUOTE) + len(QUOTE))
        at = TEXT.index("rare")
        service.apply_edits(conn, file_id, [(at, at + 4, "very rare")], EDITOR)
        res = anchors.resolve(conn, anchor_id)
        stored = conn.execute("SELECT quote FROM anchors WHERE id = %s", (anchor_id,)).fetchone()
    assert res["state"] == "ok" and res["quote"] == "Large models memorise very rare facts"
    assert stored["quote"] == res["quote"]


def test_an_anchor_from_browser_positions_resolves_to_the_same_range(temp_db):
    project = new_project()
    file_id = new_text_file(project, TEXT)
    start = TEXT.index(QUOTE)
    with db.connection() as conn:
        rel = positions.encode(store.load_state(conn, file_id),
                               [(start, positions.AFTER), (start + len(QUOTE), positions.BEFORE)])
        anchor_id = anchors.create_from_client(conn, str(project["id"]), file_id, rel[0], rel[1])
        res = anchors.to_json(anchors.resolve(conn, anchor_id))
    assert (res["start"], res["end"], res["quote"], res["state"]) == (start, start + len(QUOTE), QUOTE, "ok")
    assert isinstance(res["rel_start"], str) and isinstance(res["rel_end"], str)
