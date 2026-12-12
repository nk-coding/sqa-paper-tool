"""Guard: a browser edit made on an older state and a server-side write merge without loss."""
# ruff: noqa: F811

from db_fixtures import temp_db  # noqa: F401
from ydocs_helpers import EDITOR, new_project, new_text_file, read

from sqa_papers import db
from sqa_papers.ydocs import Actor, service, store
from sqa_papers.ydocs.text import apply_edits, capture, load_doc


def test_client_and_server_edits_on_the_same_base_both_survive(temp_db):
    file_id = new_text_file(new_project(), "Intro.\nBody text.\nEnd.\n")
    with db.connection() as conn:
        base = store.load_state(conn, file_id)
    client, ctext = load_doc(base)
    client_update = capture(client, lambda: apply_edits(ctext, [(6, 6, " Mehr Einführung.")]))

    with db.connection() as conn:  # server rewrites the end meanwhile
        service.replace_text(conn, file_id, "Intro.\nBody text.\nThe end.\n", EDITOR)
    with db.connection() as conn:  # the client's update arrives late
        store.append(conn, file_id, client_update, Actor("user"))

    assert read(file_id) == "Intro. Mehr Einführung.\nBody text.\nThe end.\n"


def test_updates_record_their_actor(temp_db):
    project = new_project()
    file_id = new_text_file(project, "x")
    with db.connection() as conn:
        service.replace_text(conn, file_id, "xy", Actor("token", user_id=str(project["owner"]["id"])))
        row = conn.execute("SELECT origin, user_id FROM ydoc_updates WHERE file_id = %s "
                           "ORDER BY id DESC LIMIT 1", (file_id,)).fetchone()
    assert row["origin"] == "token" and str(row["user_id"]) == str(project["owner"]["id"])
