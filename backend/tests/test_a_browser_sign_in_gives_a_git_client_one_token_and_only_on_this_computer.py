"""Guard (ADR 13, ``auth.git_signin``): a git credential helper gets a personal git token only after the
signed-in person approves; the code goes to a loopback address only, works once, for a few minutes, and
only with the PKCE verifier of the helper that asked."""
# ruff: noqa: F811  (pytest fixtures are imported and used as arguments)

import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlsplit

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient

from sqa_papers import db
from sqa_papers.auth import git_signin, git_tokens

LOOPBACK = "http://127.0.0.1:43117/"


def _request(**changes) -> tuple[dict, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return {"client_id": git_signin.CLIENT_ID, "response_type": "code", "redirect_uri": LOOPBACK,
            "state": "st&te=1", "code_challenge": challenge, "code_challenge_method": "S256",
            **changes}, verifier


def _approve(client: TestClient, body: dict) -> str:
    answer = client.post("/api/git/signin/decide", json={**body, "approve": True})
    assert answer.status_code == 200, answer.text
    target = urlsplit(answer.json()["redirect"])
    query = parse_qs(target.query)
    assert f"{target.scheme}://{target.netloc}{target.path}" == LOOPBACK and query["state"] == [body["state"]]
    return query["code"][0]


def _exchange(app, code: str, verifier: str, **changes):
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": LOOPBACK,
            "code_verifier": verifier, "client_id": git_signin.CLIENT_ID, **changes}
    return TestClient(app).post("/api/git/signin/token", data=form)  # the helper has no session


def test_an_approved_request_becomes_one_personal_token(app):
    client, user = signed_in(app)
    body, verifier = _request()
    assert client.post("/api/git/signin/check", json=body).json()["days"] == 180
    code = _approve(client, body)
    made = _exchange(app, code, verifier)
    assert made.status_code == 200 and made.headers["cache-control"] == "no-store"
    token = made.json()
    assert token["token_type"] == "Bearer" and token["expires_in"] == 180 * 86400
    assert git_tokens.owner_of(token["access_token"])[0].id == str(user["id"])
    assert [t["name"][:15] for t in client.get("/api/git/tokens").json()] == ["Browser sign-in"]
    again = _exchange(app, code, verifier)
    assert (again.status_code, again.json()["error"]) == (400, "invalid_grant")


def test_a_client_named_only_in_a_basic_header_is_accepted(app):
    client, _ = signed_in(app)
    body, verifier = _request()
    form = {"grant_type": "authorization_code", "code": _approve(client, body), "redirect_uri": LOOPBACK,
            "code_verifier": verifier}
    helper = TestClient(app)
    assert helper.post("/api/git/signin/token", data=form).json()["error"] == "invalid_client"
    assert helper.post("/api/git/signin/token", data=form, auth=(git_signin.CLIENT_ID, "")).status_code == 200


@pytest.mark.parametrize("uri", [
    "https://evil.example/", "http://evil.example/", "http://127.0.0.1.evil.example/", "https://127.0.0.1/",
    "http://127.0.0.1@evil.example/", "http://user@127.0.0.1/", "http://127.0.0.1/#x", "javascript:alert(1)",
    "//127.0.0.1/", "http://127.0.0.1:99999/", "http://127.0.0.1\\@evil.example/",
    "http://127.0.0.1/\r\nx", ""])
def test_a_code_never_leaves_this_computer(app, uri):
    client, _ = signed_in(app)
    body, _v = _request(redirect_uri=uri)
    for path, extra in (("check", {}), ("decide", {"approve": True}), ("decide", {"approve": False})):
        answer = client.post(f"/api/git/signin/{path}", json={**body, **extra})
        assert (answer.status_code, answer.json()["code"]) == (400, "bad_signin_request"), path


@pytest.mark.parametrize("change", [
    {"code_challenge_method": "plain"}, {"code_challenge": ""}, {"state": ""}, {"client_id": "other"},
    {"response_type": "token"}])
def test_an_incomplete_request_is_refused(app, change):
    client, _ = signed_in(app)
    body, _v = _request(**change)
    assert client.post("/api/git/signin/decide", json={**body, "approve": True}).status_code == 400


def test_only_a_signed_in_person_decides_and_no_sends_no_code(app):
    client, _ = signed_in(app)
    body, _v = _request()
    assert TestClient(app).post("/api/git/signin/decide", json={**body, "approve": True}).status_code == 401
    foreign = client.post("/api/git/signin/decide", json={**body, "approve": True},
                          headers={"Origin": "https://evil.example"})
    assert foreign.status_code == 403  # another site cannot approve with the person's cookie
    declined = client.post("/api/git/signin/decide", json={**body, "approve": False}).json()["redirect"]
    assert parse_qs(urlsplit(declined).query) == {"error": ["access_denied"], "state": [body["state"]]}


@pytest.mark.parametrize("wrong", [
    {"code_verifier": "x" * 64}, {"code_verifier": ""}, {"redirect_uri": "http://127.0.0.1:1/"}])
def test_a_code_without_its_helpers_proof_is_used_up(app, wrong):
    client, _ = signed_in(app)
    body, verifier = _request()
    code = _approve(client, body)
    assert _exchange(app, code, verifier, **wrong).json()["error"] == "invalid_grant"
    assert _exchange(app, code, verifier).json()["error"] == "invalid_grant"


@pytest.mark.parametrize("sql", ["UPDATE git_signin_codes SET expires_at = now() - interval '1 second'"
                                 " WHERE user_id = %s", "UPDATE users SET disabled = true WHERE id = %s"])
def test_a_late_code_or_a_disabled_person_gets_no_token(app, sql):
    client, user = signed_in(app)
    body, verifier = _request()
    code = _approve(client, body)
    with db.connection() as conn:
        conn.execute(sql, (user["id"],))
    assert _exchange(app, code, verifier).json()["error"] == "invalid_grant"


def test_the_setup_names_full_addresses_under_the_path_prefix(app, monkeypatch):
    from db_fixtures import override

    with override(public_base_url="https://sqa.example/paper"):
        assert git_signin.setup() == {
            "origin": "https://sqa.example", "client_id": git_signin.CLIENT_ID,
            "authorize_url": "https://sqa.example/paper/authorize-git",
            "token_url": "https://sqa.example/paper/api/git/signin/token"}
