"""Sign-in with SQA (Keycloak, OIDC): browser redirects, not JSON (docs/develop/auth.md).

``GET /api/auth/oidc/login?next=/p/…`` sends the browser to Keycloak with a signed state cookie;
``GET /api/auth/oidc/callback`` finishes the flow, provisions the account and starts the normal
session. Failures land on ``/login?error=oidc_<code>``; details go to the log only.
"""

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from ...auth import oidc, provisioning, sessions
from ...config import settings
from ..deps import public
from ..errors import api_error
from .auth import set_session_cookie

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth/oidc", tags=["auth"])


def _require_oidc() -> None:
    if not settings.oidc_enabled:
        raise api_error(404, "OIDC sign-in is not enabled", "not_found")


def _to_login(code: str) -> RedirectResponse:
    query = urlencode({"error": f"oidc_{code}"})
    response = RedirectResponse(f"{settings.base_path}/login?{query}", status_code=303)
    response.delete_cookie(oidc.STATE_COOKIE, path=oidc.state_cookie_path())
    return response


@router.get("/login", dependencies=[Depends(public)])
def oidc_login(next: str = "/") -> RedirectResponse:
    _require_oidc()
    try:
        start = oidc.begin(next)
    except oidc.OidcError as exc:
        log.warning("OIDC sign-in cannot start: %s", exc)
        return _to_login(exc.code)
    response = RedirectResponse(start.url, status_code=303)
    # SameSite=Lax: the provider's redirect back is a top-level GET, which still carries it.
    response.set_cookie(oidc.STATE_COOKIE, start.cookie, max_age=oidc.STATE_TTL, httponly=True,
                        samesite="lax", secure=settings.cookie_secure, path=oidc.state_cookie_path())
    return response


@router.get("/callback", dependencies=[Depends(public)])
def oidc_callback(request: Request, code: str = "", state: str = "", error: str = "") -> RedirectResponse:
    _require_oidc()
    if error:
        log.info("OIDC provider answered with error %r", error[:100])
        return _to_login("denied")
    try:
        claims, next_path = oidc.finish(code, state, request.cookies.get(oidc.STATE_COOKIE, ""))
        user = provisioning.sync_user(claims)
    except oidc.OidcError as exc:
        log.warning("OIDC sign-in failed (%s): %s", exc.code, exc)
        return _to_login(exc.code)
    # next_path is an app path ("/p/…"); the browser needs it under the app's prefix.
    response = RedirectResponse(f"{settings.base_path}{next_path}", status_code=303)
    response.delete_cookie(oidc.STATE_COOKIE, path=oidc.state_cookie_path())
    set_session_cookie(response, sessions.create_session(user.id))
    return response
