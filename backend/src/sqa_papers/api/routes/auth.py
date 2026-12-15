"""Sign-in with a local account; the session lives in an HttpOnly cookie.

Which sign-ins exist depends on ``AUTH_MODE`` (docs/develop/auth.md): ``local`` (dev/test),
``oidc`` (Keycloak, ``auth_oidc.py``; the Helm chart's only mode) or ``both``. In ``oidc`` mode the
password form answers 403 unless ``EMERGENCY_LOCAL_ADMIN`` is on, and then admits local admins only.
"""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from ...auth import oidc, sessions, users
from ...auth.ratelimit import SlidingWindow, client_address
from ...config import settings
from ..deps import User, current_user, public
from ..errors import api_error

router = APIRouter(prefix="/auth", tags=["auth"])
_login_failures = SlidingWindow(settings.login_attempts_per_15min)


class LoginBody(BaseModel):
    username: str
    password: str


class PasswordBody(BaseModel):
    old_password: str
    new_password: str


def set_session_cookie(response: Response, value: str) -> None:
    response.set_cookie(
        settings.session_cookie, value, max_age=settings.session_days * 86400,
        httponly=True, samesite="lax", secure=settings.cookie_secure,
        path=settings.base_path or "/",
    )


@router.get("/config", dependencies=[Depends(public)])
def auth_config() -> dict:
    """What the login page offers: the OIDC button and/or the password form."""
    emergency = settings.emergency_local_admin and not settings.local_login_enabled
    return {"oidc": settings.oidc_enabled, "local": settings.local_login_enabled or emergency,
            "emergency": emergency}


@router.post("/login", dependencies=[Depends(public)])
def login(body: LoginBody, request: Request, response: Response) -> dict:
    emergency = settings.emergency_local_admin and not settings.local_login_enabled
    if not (settings.local_login_enabled or emergency):
        raise api_error(403, "password sign-in is disabled; sign in with SQA", "local_login_disabled")
    ip = client_address(request, settings.trusted_proxies)
    keys = (f"ip:{ip}", f"user:{body.username.strip().lower()}")
    if not _login_failures.attempt(*keys):  # counted before the password check, atomically
        raise api_error(429, "too many failed sign-in attempts; try again in 15 minutes", "rate_limited")
    user = users.authenticate(body.username, body.password)
    if user is not None and emergency and not user.is_admin:
        user = None  # emergency access is for local admins only; same answer as a wrong password
    if user is None:
        raise api_error(401, "wrong username or password", "bad_credentials")
    _login_failures.forgive(keys[0])
    _login_failures.reset(keys[1])
    set_session_cookie(response, sessions.create_session(user.id))
    return user.public()


@router.post("/logout", dependencies=[Depends(public)])
def logout(request: Request, response: Response) -> dict:
    value = request.cookies.get(settings.session_cookie)
    user = sessions.user_for_session(value) if value else None
    if value:
        sessions.end_session(value)
    response.delete_cookie(settings.session_cookie, path=settings.base_path or "/")
    # With OIDC_LOGOUT the browser also ends its Keycloak session (else "Sign in with SQA" is silent).
    logout_url = oidc.logout_url() if user and user.auth_source == "oidc" else None
    return {"ok": True, "logout_url": logout_url}


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return user.public()


@router.post("/password")
def change_password(body: PasswordBody, response: Response, user: User = Depends(current_user)) -> dict:
    if user.auth_source != "local":
        raise api_error(400, "this account signs in via OIDC and has no password", "no_local_password")
    try:
        ok = users.change_password(user.id, body.old_password, body.new_password)
    except users.UserError as exc:
        raise api_error(400, str(exc), "weak_password") from exc
    if not ok:
        raise api_error(400, "current password is wrong", "bad_credentials")
    # update_user dropped all sessions (signs out other browsers); renew this one.
    set_session_cookie(response, sessions.create_session(user.id))
    return {"ok": True}
