"""Guard: the app served under a path prefix (PUBLIC_BASE_URL=http://<ip>/paper, behind a gateway that
forwards /paper/… unchanged to the frontend's nginx, which maps it onto the root). The browser only
ever sees /paper/…: sign-in redirects, the session and sign-in state cookies and the URLs the API
hands out carry the prefix. A malformed prefix is refused at start."""
# ruff: noqa: F811

import dataclasses
import uuid
from datetime import datetime

from db_fixtures import app, override, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from oidc_fake_provider import claims_for, fake_keycloak
from starlette.applications import Starlette
from starlette.routing import Mount

from sqa_papers.auth import users
from sqa_papers.builds import service
from sqa_papers.config import settings, transport_problems

BASE = "http://192.0.2.10/paper"


def test_local_sign_in_and_out_set_the_session_cookie_on_the_prefix(app):
    name = f"u{uuid.uuid4().hex[:8]}"
    users.create_user(name, "password123")
    with override(public_base_url=BASE):
        client = TestClient(app)
        resp = client.post("/api/auth/login", json={"username": name, "password": "password123"})
        assert resp.status_code == 200, resp.text
        cookie = resp.headers["set-cookie"]
        assert "Path=/paper;" in cookie or cookie.endswith("Path=/paper")
        out = client.post("/api/auth/logout")
        assert "Path=/paper" in out.headers["set-cookie"]


def test_oidc_sign_in_redirects_and_its_state_cookie_stay_under_the_prefix(app):
    # The gateway + the frontend's nginx: /paper/… reaches the app as /… (cookies keep their path).
    gateway = Starlette(routes=[Mount("/paper", app=app)])
    with override(public_base_url=BASE), fake_keycloak() as provider:
        client = TestClient(gateway, follow_redirects=False)
        start = client.get("/paper/api/auth/oidc/login", params={"next": "/p/123/files"})
        assert "Path=/paper/api/auth/oidc" in start.headers["set-cookie"]
        callback = provider.authorize(start.headers["location"], claims_for(uuid.uuid4().hex))
        done = client.get("/paper/api/auth/oidc/callback", params=callback)
        assert done.headers["location"] == "/paper/p/123/files"
        assert client.get("/paper/api/auth/me").status_code == 200
        failed = client.get("/paper/api/auth/oidc/callback", params={"error": "access_denied"})
        assert failed.headers["location"].startswith("/paper/login?error=")


def test_build_urls_for_agents_carry_the_prefix():
    row = {"id": uuid.uuid4(), "project_id": "p1", "number": 3, "status": "success", "engine": "pdflatex",
           "main_path": "main.tex", "started_at": datetime.now(), "finished_at": None,
           "duration_ms": 1, "counts": {}, "pdf_sha256": "x", "synctex_sha256": "x", "log_sha256": "x",
           "positions_status": None}
    with override(public_base_url=BASE):
        assert service.to_api(row, False)["pdf_url"] == "/paper/api/projects/p1/builds/3/output.pdf"
    with override(public_base_url="http://192.0.2.10"):
        assert service.to_api(row, False)["pdf_url"] == "/api/projects/p1/builds/3/output.pdf"


def test_a_malformed_prefix_is_refused():
    def problems(url: str) -> list[str]:
        s = dataclasses.replace(settings, public_base_url=url, app_env="development",
                                allow_insecure_http=True)
        return [p for p in transport_problems(s) if "PUBLIC_BASE_URL" in p]

    assert problems("http://192.0.2.10/paper") == []
    assert problems("http://192.0.2.10/apps/paper/") == []
    assert problems("http://192.0.2.10/pa per")
    assert problems("http://192.0.2.10/paper?x=1")
