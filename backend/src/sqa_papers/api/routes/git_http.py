"""Smart-HTTP git endpoints ``/git/<slug>.git/…`` and ``/git/s/<share token>/<slug>.git/…``.

These live outside ``/api``: the app includes ``root_router`` without a prefix (``router``
is deliberately absent so the module is not mounted under ``/api``). The gate
``git_access`` (HTTP Basic or path share token) answers 401 with ``WWW-Authenticate`` so
git clients prompt for credentials.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ...gitrepo import access, smart_http
from ...gitrepo.access import GitAccess

root_router = APIRouter(tags=["git"])
REALM = 'Basic realm="SQA Paper Tool git", charset="UTF-8"'

access.install_log_scrubber()


def git_access(request: Request) -> GitAccess:
    """Gate: Basic (personal git token, user + agent token with scope ``git``, or ``share`` + share token)
    or path token."""
    params = request.path_params
    try:
        found = access.resolve(params.get("slug", ""), request.headers.get("authorization"),
                               params.get("share_token"))
    except access.NoSuchRepository:
        raise HTTPException(404, detail={"detail": "no such repository, or this account is not a member",
                                         "code": "not_found"}) from None
    if found is None:
        headers = None if params.get("share_token") else {"WWW-Authenticate": REALM}
        raise HTTPException(401, detail={"detail": "git access needs credentials", "code": "unauthorized"},
                            headers=headers)
    return found


git_access.__auth_gate__ = True  # type: ignore[attr-defined]


@root_router.api_route("/git/{slug}.git/{git_path:path}", methods=["GET", "POST"])
async def git_repo(request: Request, git_path: str, who: GitAccess = Depends(git_access)) -> Response:
    return await smart_http.handle(request, who, git_path)


@root_router.api_route("/git/s/{share_token}/{slug}.git/{git_path:path}", methods=["GET", "POST"])
async def git_repo_shared(request: Request, git_path: str, who: GitAccess = Depends(git_access)) -> Response:
    return await smart_http.handle(request, who, git_path)
