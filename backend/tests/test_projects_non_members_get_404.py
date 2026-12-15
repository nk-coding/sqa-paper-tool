"""Guards: a project is invisible to everyone but its members (admins included)."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from test_projects_support import live_text, owner_with_project  # noqa: F401


def _routes(pid: str, file_id: str) -> list[tuple[str, str]]:
    return [("GET", f"/api/projects/{pid}"), ("GET", f"/api/projects/{pid}/files"),
            ("GET", f"/api/projects/{pid}/members"), ("GET", f"/api/projects/{pid}/download.zip"),
            ("GET", f"/api/projects/{pid}/files/{file_id}/raw"), ("GET", f"/api/projects/{pid}/share-links"),
            ("GET", f"/api/projects/{pid}/events"),
            ("PATCH", f"/api/projects/{pid}"), ("DELETE", f"/api/projects/{pid}"),
            ("DELETE", f"/api/projects/{pid}/files/{file_id}")]


def test_strangers_and_admins_who_are_not_members_get_404(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    file_id = owner.get(f"/api/projects/{pid}/files").json()[0]["id"]
    stranger, _ = signed_in(app)
    admin, _ = signed_in(app, role="admin")
    for client in (stranger, admin):
        for method, url in _routes(pid, file_id):
            assert client.request(method, url, json={}).status_code == 404, (method, url)
        assert all(p["id"] != pid for p in client.get("/api/projects").json())
    assert owner.get(f"/api/projects/{pid}").status_code == 200


def test_without_credentials_it_is_401(app, live_text):
    _, _, project = owner_with_project(app)
    anon = TestClient(app)
    assert anon.get(f"/api/projects/{project['id']}/files").status_code == 401
    assert anon.get("/api/projects").status_code == 401


def test_members_see_their_role(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    reader, reader_row = signed_in(app)
    member_url = f"/api/projects/{pid}/members/{reader_row['id']}"
    assert owner.put(member_url, json={"role": "viewer"}).status_code == 404  # adding is inviting
    invite = {"user_id": str(reader_row["id"]), "role": "viewer"}
    sent = owner.post(f"/api/projects/{pid}/invitations", json=invite)
    assert reader.post(f"/api/invitations/{sent.json()['id']}/accept").status_code == 200
    assert reader.get(f"/api/projects/{pid}").json()["role"] == "viewer"
    assert [p["role"] for p in reader.get("/api/projects").json() if p["id"] == pid] == ["viewer"]
    assert reader.post(f"/api/projects/{pid}/files", json={"path": "x.tex"}).status_code == 403
    assert reader.put(member_url, json={"role": "editor"}).status_code == 403
    assert owner.delete(member_url).status_code == 204
    assert reader.get(f"/api/projects/{pid}").status_code == 404
