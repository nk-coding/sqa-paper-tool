"""Guard: the live raw route serves project files so they cannot run script on the app origin:
``nosniff`` and ``CSP: sandbox`` always, text as an inert text type, SVG (and anything that is not a
PNG/JPEG/GIF/WebP/PDF) as an attachment, HTML never as HTML."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project  # noqa: F401

SVG = '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(document.cookie)"/>'
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _raw(client, pid: str, path: str):
    resp = client.get(f"/api/projects/{pid}/files/{files_by_path(client, pid)[path]['id']}/raw")
    assert resp.status_code == 200, resp.text
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["content-security-policy"] == "sandbox"
    return resp


def test_raw_files_never_run_script_on_the_app_origin(app, live_text):
    client, _, project = owner_with_project(app, template="empty")
    pid = project["id"]
    for path, content in (("evil.svg", SVG), ("evil.html", "<script>alert(1)</script>")):
        assert (
            client.post(f"/api/projects/{pid}/files", json={"path": path, "content": content}).status_code
            == 201
        )
    upload = client.post(f"/api/projects/{pid}/files/upload", files={"file": ("fig.png", PNG, "image/png")})
    assert upload.status_code == 201, upload.text
    svg = _raw(client, pid, "evil.svg")
    assert svg.headers["content-disposition"].startswith("attachment")
    html = _raw(client, pid, "evil.html")
    assert html.headers["content-type"].startswith("text/plain")
    png = _raw(client, pid, "fig.png")
    assert png.headers["content-type"] == "image/png" and png.headers["content-disposition"].startswith(
        "inline"
    )
