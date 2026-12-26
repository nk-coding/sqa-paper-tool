"""Guard: *Settings → About* lists every Python package the server runs, with its version and licence, and
gives the licence texts it ships; only to signed-in users (exact versions are nobody else's business), and
never a file outside a package's own metadata."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient

from sqa_papers import notices


def test_every_package_names_its_licence():
    found = {p["name"]: p for p in notices.packages()}
    assert {"fastapi", "psycopg", "pypdfium2"} <= found.keys()
    assert notices.OWN not in found
    assert [name for name, p in found.items() if not p["license"] or not p["version"]] == []


def test_the_texts_come_from_the_package_alone():
    assert "Permission is hereby granted" in (notices.text("fastapi") or "")
    assert notices.text("../../etc/passwd") is None


def test_only_signed_in_users_read_the_list(app):
    assert TestClient(app).get("/api/licenses").status_code == 401
    client, _user = signed_in(app)
    assert any(p["name"] == "fastapi" for p in client.get("/api/licenses").json())
    assert "Permission" in client.get("/api/licenses/fastapi").json()["text"]
    assert client.get("/api/licenses/no-such-package").status_code == 404
