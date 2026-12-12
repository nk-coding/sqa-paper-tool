"""Guards: viewers may search but not replace (editors may); generated files are found
but never replaced."""
# ruff: noqa: F811

from urllib.parse import quote

from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from project_search_support import project_with, search, text_of
from test_projects_support import live_text, share_link  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import store, textdocs


def test_a_viewer_link_searches_but_cannot_replace(app, live_text):
    owner, pid, files = project_with(app, {"main.tex": "Attention.\n"})
    guest = TestClient(app, headers={"X-Share-Token": share_link(owner, pid, "viewer")["token"],
                                     "X-Guest-Name": quote("Gast")})
    assert search(guest, pid, "attention").json()["total"] == 1
    resp = guest.post(f"/api/projects/{pid}/replace", json={"q": "Attention", "replacement": "Focus"})
    assert resp.status_code == 403
    editor = TestClient(app, headers={"X-Share-Token": share_link(owner, pid, "editor")["token"]})
    done = editor.post(f"/api/projects/{pid}/replace", json={"q": "Attention.", "replacement": "Focus."})
    assert done.json()["total"] == 1
    assert text_of(files["main.tex"]["id"]) == "Focus.\n"


def test_generated_files_are_searched_but_skipped_by_replace(app, live_text):
    owner, pid, _ = project_with(app, {"main.tex": "Attention.\n"})
    with db.connection() as conn:
        bib = store.create_text_file(conn, pid, "refs.bib", "@misc{attention}\n", textdocs.system_actor(),
                                     generated="sqa-refs")
    assert {f["path"] for f in search(owner, pid, "attention").json()["files"]} == {"main.tex", "refs.bib"}
    resp = owner.post(f"/api/projects/{pid}/replace", json={"q": "attention", "replacement": "focus"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["skipped"] == ["refs.bib"] and resp.json()["total"] == 1
    assert text_of(str(bib["id"])) == "@misc{attention}\n"
