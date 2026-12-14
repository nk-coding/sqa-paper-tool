"""Guards: a comment link (share link with the commenter role) gives a guest what a commenter member
has: comment threads, replies and suggestions, but no file changes, no deciding on suggestions, no
project management and a read-only live document."""
# ruff: noqa: F811

from types import SimpleNamespace
from urllib.parse import quote

from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import files_by_path, live_text, owner_with_project, share_link  # noqa: F401


def _comment_guest(app, owner, pid: str) -> TestClient:
    token = share_link(owner, pid, "commenter")["token"]
    return TestClient(app, headers={"X-Share-Token": token, "X-Guest-Name": quote("Rev. Iewer")})


def test_a_comment_link_comments_and_suggests(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    guest = _comment_guest(app, owner, pid)
    assert guest.get(f"/api/projects/{pid}").json()["role"] == "commenter"
    fid = files_by_path(guest, pid)["main.tex"]["id"]
    thread = guest.post(f"/api/projects/{pid}/threads", json={"file_id": fid, "start": 0, "end": 5,
                                                              "body": "Why this class?"})
    assert thread.status_code == 201, thread.text
    assert thread.json()["comments"][0]["guest_name"] == "Rev. Iewer"
    reply = guest.post(f"/api/projects/{pid}/threads/{thread.json()['id']}/comments", json={"body": "PS"})
    assert reply.status_code == 201
    suggestion = guest.post(f"/api/projects/{pid}/suggestions",
                            json={"file_id": fid, "start": 0, "end": 5, "replacement": "%"})
    assert suggestion.status_code == 201, suggestion.text
    assert guest.post(f"/api/projects/{pid}/suggestions/{suggestion.json()['id']}/accept").status_code == 403


def test_a_comment_link_cannot_edit_or_manage_the_project(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    guest = _comment_guest(app, owner, pid)
    main = files_by_path(guest, pid)["main.tex"]
    assert guest.post(f"/api/projects/{pid}/files", json={"path": "x.tex"}).status_code == 403
    assert guest.delete(f"/api/projects/{pid}/files/{main['id']}").status_code == 403
    assert guest.patch(f"/api/projects/{pid}", json={"title": "mine"}).status_code == 403
    assert guest.post(f"/api/projects/{pid}/share-links", json={"role": "commenter"}).status_code == 403
    assert guest.get(f"/api/projects/{pid}/share-links").status_code == 403


def test_a_comment_links_live_document_stays_read_only(app, live_text):
    from sqa_papers.api.routes.ydoc_ws import writable
    from sqa_papers.projects.access import viewer_for_ws

    owner, _, project = owner_with_project(app)
    pid = project["id"]

    def ws_viewer(role: str):
        query = {"share": share_link(owner, pid, role)["token"], "guest": "Ann"}
        return viewer_for_ws(SimpleNamespace(headers={}, cookies={}, query_params=query), pid)

    commenter = ws_viewer("commenter")
    assert (commenter.role, commenter.can("commenter")) == ("commenter", True)
    assert not writable(commenter, generated=False)
    assert writable(ws_viewer("editor"), generated=False)


def test_share_links_know_only_viewer_commenter_and_editor(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    assert owner.post(f"/api/projects/{pid}/share-links", json={"role": "owner"}).status_code == 422
    share_link(owner, pid, "commenter")  # the database CHECK (migration 015) accepts it too
    assert [link["role"] for link in owner.get(f"/api/projects/{pid}/share-links").json()] == ["commenter"]
