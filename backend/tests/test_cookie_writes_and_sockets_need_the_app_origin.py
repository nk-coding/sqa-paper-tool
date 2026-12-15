"""Guard: unsafe requests and websocket handshakes that carry the session cookie need the app's Origin.

A page on a sibling host of the same site gets the ``SameSite=Lax`` cookie too; only the Origin
check (``api/origin.py``) tells it apart. Token, share-link and cookie-less requests stay untouched.
"""

from dataclasses import replace

import pytest
from conftest import app_origin
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from sqa_papers.api import origin
from sqa_papers.api.app import create_app
from sqa_papers.config import settings

EVIL = "https://evil.example"


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(origin.OriginCheck)

    @app.post("/write")
    def write() -> dict:
        return {"ok": True}

    @app.websocket("/ws")
    async def ws(socket: WebSocket) -> None:
        await socket.accept()
        await socket.send_text("hello")
        await socket.close()

    return app


@pytest.fixture
def client() -> TestClient:
    return TestClient(_app())


def _with_cookie(client: TestClient) -> TestClient:
    client.cookies.set(settings.session_cookie, "s3ssion")
    return client


def test_a_cookie_write_from_another_origin_is_refused(client):
    response = _with_cookie(client).post("/write", headers={"Origin": EVIL})
    assert response.status_code == 403 and response.json()["code"] == "origin_mismatch"


def test_a_cookie_write_without_an_origin_is_refused(client):
    assert _with_cookie(client).post("/write", headers={"Origin": ""}).status_code == 403
    assert _with_cookie(client).post("/write", headers={"Origin": "null"}).status_code == 403
    cookie = (b"cookie", f"{settings.session_cookie}=x".encode())
    scope = {"type": "http", "method": "DELETE", "headers": [cookie]}
    assert origin.needs_check(scope, settings.session_cookie)


def test_a_cookie_write_from_the_app_passes(client):
    assert _with_cookie(client).post("/write", headers={"Origin": app_origin()}).status_code == 200


def test_requests_without_the_session_cookie_or_safe_methods_are_not_checked(client):
    assert client.post("/write", headers={"Origin": EVIL, "Authorization": "Bearer x"}).status_code == 200
    assert client.post("/write", headers={"Origin": EVIL, "X-Share-Token": "t"}).status_code == 200
    client.cookies.set("other_cookie", "1")
    assert client.post("/write", headers={"Origin": EVIL}).status_code == 200
    assert _with_cookie(client).get("/write", headers={"Origin": EVIL}).status_code == 405  # reached the app


def test_a_websocket_with_the_cookie_from_another_origin_is_refused(client):
    with pytest.raises(WebSocketDisconnect) as refused:
        with _with_cookie(client).websocket_connect("/ws", headers={"Origin": EVIL}):
            pass
    assert refused.value.code == 1008


def test_a_websocket_from_the_app_or_without_the_cookie_opens(client):
    with client.websocket_connect("/ws", headers={"Origin": EVIL}) as ws:  # share-link guest, no cookie
        assert ws.receive_text() == "hello"
    with _with_cookie(client).websocket_connect("/ws", headers={"Origin": app_origin()}) as ws:
        assert ws.receive_text() == "hello"


def test_only_development_and_test_accept_loopback_aliases():
    local = replace(settings, public_base_url="http://localhost:5173", app_env="development")
    assert "http://127.0.0.1:5173" in origin.allowed_origins(local)
    assert "http://127.0.0.1:5174" not in origin.allowed_origins(local)
    prod = replace(settings, public_base_url="https://papers.example/paper", app_env="production")
    assert origin.allowed_origins(prod) == {"https://papers.example"}


def test_the_app_installs_the_check_and_strict_json_content_types():
    app = create_app(with_mcp=False)
    assert any(m.cls is origin.OriginCheck for m in app.user_middleware)
    assert TestClient(app).post("/api/auth/login", content='{"username": "a", "password": "b"}',
                                headers={"Content-Type": "text/plain"}).status_code == 422
