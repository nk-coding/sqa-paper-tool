"""A person's own login to git (ADR 13, docs/develop/auth.md#personal-git-tokens).

- ``/git/tokens``: the caller's personal git tokens; create (secret shown once), revoke.
- ``/git/setup``: the addresses a git credential helper needs (the copyable setup commands).
- ``/git/signin/…``: browser sign-in. ``check`` and ``decide`` serve the ``/authorize-git`` page and need
  the person's session; ``token`` is called by the credential helper, which has none: the one-time code
  and its PKCE verifier are its proof. Errors there follow RFC 6749 (``{"error": …}``).

Only signed-in people manage these tokens: agent tokens and share-link guests have no session.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ... import db
from ...auth import git_signin, git_tokens
from ...auth.git_signin import SignInRequest
from ...auth.tokens import TokenLimitError
from ...gitrepo.access import parse_basic
from ..deps import User, current_user, public
from ..errors import api_error

log = logging.getLogger(__name__)
router = APIRouter(prefix="/git", tags=["git-login"])

NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


class CreateGitToken(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"\S")
    expires_days: int = Field(default=git_tokens.DEFAULT_DAYS, ge=1, le=git_tokens.MAX_DAYS)


class SignInBody(BaseModel):
    client_id: str = Field(max_length=200)
    response_type: str = Field(max_length=50)
    redirect_uri: str = Field(max_length=500)
    state: str = Field(max_length=1000)
    code_challenge: str = Field(max_length=200)
    code_challenge_method: str = Field(max_length=20)

    def request(self) -> SignInRequest:
        return SignInRequest(**{k: getattr(self, k) for k in SignInRequest.__dataclass_fields__})


class DecideBody(SignInBody):
    approve: bool


@router.get("/setup")
def setup(user: User = Depends(current_user)) -> dict:
    return git_signin.setup()


@router.get("/tokens")
def list_tokens(user: User = Depends(current_user)) -> list[dict]:
    return git_tokens.of_user(user.id)


@router.post("/tokens", status_code=201)
def create_token(body: CreateGitToken, user: User = Depends(current_user)) -> dict:
    try:
        with db.connection() as conn:
            return git_tokens.create(conn, user.id, body.name.strip(), body.expires_days)
    except TokenLimitError as exc:
        raise api_error(409, str(exc), "token_limit") from exc


@router.delete("/tokens/{token_id}")
def revoke_token(token_id: UUID, user: User = Depends(current_user)) -> dict:
    if not git_tokens.revoke(user.id, str(token_id)):
        raise api_error(404, "no such token")
    return {"ok": True}


@router.post("/signin/check")
def check_signin(body: SignInBody, user: User = Depends(current_user)) -> dict:
    """Whether the page may offer this request for approval."""
    try:
        git_signin.check(body.request())
    except git_signin.BadRequest as exc:
        raise api_error(400, str(exc), "bad_signin_request") from exc
    return {"ok": True, "days": git_tokens.DEFAULT_DAYS}


@router.post("/signin/decide")
def decide_signin(body: DecideBody, user: User = Depends(current_user)) -> dict:
    """The person's answer → where the browser goes next (the helper's loopback address)."""
    try:
        if not body.approve:
            return {"redirect": git_signin.decline(body.request())}
        return {"redirect": git_signin.approve(body.request(), user.id)}
    except git_signin.BadRequest as exc:
        raise api_error(400, str(exc), "bad_signin_request") from exc
    except TokenLimitError as exc:
        raise api_error(409, str(exc), "token_limit") from exc


def _refused(error: str, description: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": error, "error_description": description}, status_code=status,
                        headers=NO_STORE)


@router.post("/signin/token", dependencies=[Depends(public)])
def exchange_code(request: Request, grant_type: str = Form(""), code: str = Form(""),
                  redirect_uri: str = Form(""), code_verifier: str = Form(""),
                  client_id: str = Form("")) -> JSONResponse:
    if grant_type != "authorization_code":
        return _refused("unsupported_grant_type", "only the authorization_code grant is supported")
    # Helpers name the client in the form, in a Basic header, or both; it proves nothing (PKCE does).
    basic = parse_basic(request.headers.get("authorization"))
    if (client_id or (basic[0] if basic else "")) != git_signin.CLIENT_ID:
        return _refused("invalid_client", "unknown client", 401)
    try:
        made = git_signin.redeem(code, redirect_uri, code_verifier)
    except TokenLimitError as exc:
        return _refused("access_denied", str(exc))
    if made is None:
        return _refused("invalid_grant", "the code is invalid, expired or already used")
    log.info("git browser sign-in issued token %s", made["token"]["prefix"])
    return JSONResponse({"access_token": made["secret"], "token_type": "Bearer", "scope": "git",
                         "expires_in": git_tokens.DEFAULT_DAYS * 86400}, headers=NO_STORE)
