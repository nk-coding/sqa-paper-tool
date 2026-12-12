"""Guards: share links give exactly their role, are revocable, scoped to one project and audited."""
# ruff: noqa: F811

from urllib.parse import quote

from db_fixtures import app, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import files_by_path, live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers import db


def _guest(app, token: str, name: str = "Gäst") -> TestClient:
    return TestClient(app, headers={"X-Share-Token": token, "X-Guest-Name": quote(name)})


def test_a_viewer_link_reads_but_cannot_edit(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    guest = _guest(app, share_link(owner, pid, "viewer")["token"])
    files = files_by_path(guest, pid)
    assert guest.get(f"/api/projects/{pid}").json()["role"] == "viewer"
    assert guest.get(f"/api/projects/{pid}/files/{files['main.tex']['id']}/raw").status_code == 200
    assert guest.get(f"/api/projects/{pid}/download.zip").status_code == 200
    assert guest.post(f"/api/projects/{pid}/files", json={"path": "x.tex"}).status_code == 403
    assert guest.delete(f"/api/projects/{pid}/files/{files['main.tex']['id']}").status_code == 403
    assert guest.patch(f"/api/projects/{pid}", json={"title": "mine"}).status_code == 403


def test_an_edit_link_edits_but_cannot_manage_the_project(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    guest = _guest(app, share_link(owner, pid, "editor")["token"])
    assert guest.post(f"/api/projects/{pid}/files", json={"path": "notes.tex"}).status_code == 201
    assert guest.post(f"/api/projects/{pid}/share-links", json={"role": "editor"}).status_code == 403
    assert guest.get(f"/api/projects/{pid}/share-links").status_code == 403
    assert guest.delete(f"/api/projects/{pid}").status_code == 403


def test_the_query_form_works_and_revoking_ends_access(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    link = share_link(owner, pid, "viewer")
    assert link["url"].endswith("/s/" + link["token"])
    anon = TestClient(app)
    assert anon.get(f"/api/projects/{pid}/files", params={"share": link["token"]}).status_code == 200
    opened = anon.get(f"/api/share/{link['token']}")
    assert opened.json() == {"project_id": pid, "title": project["title"], "role": "viewer"}
    assert all("token" not in row for row in owner.get(f"/api/projects/{pid}/share-links").json())
    assert owner.delete(f"/api/projects/{pid}/share-links/{link['id']}").status_code == 204
    assert anon.get(f"/api/projects/{pid}/files", params={"share": link["token"]}).status_code == 401
    assert anon.get(f"/api/share/{link['token']}").status_code == 404
    assert anon.get("/api/share/sqa_share_nope").status_code == 404


def test_a_link_opens_only_its_own_project(app, live_text):
    owner, _, project = owner_with_project(app)
    other, _, other_project = owner_with_project(app)
    token = share_link(owner, project["id"], "editor")["token"]
    assert _guest(app, token).get(f"/api/projects/{other_project['id']}/files").status_code == 404


def test_link_use_is_audited_with_the_guest_name(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    link = share_link(owner, pid, "viewer")
    _guest(app, link["token"], "Dr. Gäst").get(f"/api/projects/{pid}/files")
    with db.connection() as conn:
        rows = conn.execute("SELECT tool, detail FROM audit_log WHERE project_id = %s", (pid,)).fetchall()
        used = conn.execute("SELECT last_used_at FROM project_share_links WHERE id = %s",
                            (link["id"],)).fetchone()
    assert any(r["detail"].get("guest_name") == "Dr. Gäst" and r["detail"]["share_link_id"] == link["id"]
               for r in rows)
    assert used["last_used_at"] is not None
    stored = owner.get(f"/api/projects/{pid}/share-links").json()[0]
    assert link["token"].split("_")[3] not in str(stored)  # the secret is never shown again


def test_websockets_follow_the_same_rules(app, live_text):
    from types import SimpleNamespace

    import pytest

    from sqa_papers.projects.access import AccessDenied, viewer_for_ws

    owner, _, project = owner_with_project(app)
    pid = project["id"]
    token = share_link(owner, pid, "viewer")["token"]

    def ws(query: dict) -> SimpleNamespace:
        return SimpleNamespace(headers={}, cookies={}, query_params=query)

    viewer = viewer_for_ws(ws({"share": token, "guest": "Ann%20B"}), pid)
    assert (viewer.role, viewer.guest_name, viewer.can("editor")) == ("viewer", "Ann B", False)
    assert viewer.actor().origin == "guest"
    with pytest.raises(AccessDenied) as denied:
        viewer_for_ws(ws({}), pid)
    assert denied.value.status == 401
