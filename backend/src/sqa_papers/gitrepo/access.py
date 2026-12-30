"""Who may use a project's repository over smart HTTP.

- HTTP Basic with a personal git token (``auth.git_tokens``, ADR 13) as the password, any user name
  (credential helpers send their own): every project its owner is a member of; role = membership. A valid
  one without access is answered 404, not 401: git deletes a saved login on 401, and this one still works
  for the person's other projects.
- HTTP Basic: user name + agent token (scope ``git``) of a project member, only for the token's own
  project; role = membership.
- HTTP Basic with user name ``share`` + share token, or the share token in the URL path
  (``/git/s/<token>/<slug>.git``); role = link role (``viewer``/``commenter`` → fetch, ``editor`` → push).

Tokens are never logged; ``sqa_papers.logscrub`` (re-exported here) redacts them in log records.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
from dataclasses import dataclass

from .. import db
from ..access import audit as audit_log
from ..auth import git_tokens, tokens
from ..logscrub import ScrubSecrets as ScrubShareTokens  # noqa: F401 - re-exported
from ..logscrub import install as install_log_scrubber  # noqa: F401 - re-exported
from ..logscrub import scrub  # noqa: F401 - re-exported
from . import bridge

log = logging.getLogger(__name__)

PUSH_ROLES = ("editor", "owner")


class NoSuchRepository(Exception):
    """The login is valid, but there is no such project or the person is not a member of it."""


@dataclass(frozen=True)
class GitAccess:
    project_id: str
    slug: str
    role: str
    user_id: str | None = None
    username: str | None = None
    token_id: str | None = None
    share_link_id: str | None = None

    @property
    def can_push(self) -> bool:
        return self.role in PUSH_ROLES

    @property
    def can_rewrite(self) -> bool:
        """Whether a force push may replace the history: owners themselves, never a share link."""
        return self.role == "owner" and self.share_link_id is None

    @property
    def remote_user(self) -> str:
        return self.username or f"share-{(self.share_link_id or 'link')[:8]}"


def parse_basic(header: str | None) -> tuple[str, str] | None:
    scheme, _, value = (header or "").partition(" ")
    if scheme.lower() != "basic" or not value:
        return None
    try:
        decoded = base64.b64decode(value.strip(), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return None
    user, sep, password = decoded.partition(":")
    return (user, password) if sep else None


def _project(conn, slug: str) -> dict | None:
    return conn.execute("SELECT id, slug FROM projects WHERE slug = %s AND deleted_at IS NULL",
                        (slug,)).fetchone()


def by_share_token(slug: str, token: str) -> GitAccess | None:
    access_mod = bridge.required("sqa_papers.projects.access")
    with db.connection() as conn:
        project = _project(conn, slug)
        link = access_mod.resolve_share_token(conn, token)
    if project is None or link is None or str(link["project_id"]) != str(project["id"]):
        return None
    return GitAccess(str(project["id"]), slug, link["role"], share_link_id=str(link["id"]))


def by_agent_token(slug: str, username: str, token: str) -> GitAccess | None:
    principal = tokens.principal_for_token(token)
    if principal is None or not principal.has("git"):
        return None
    if principal.user.username != username.strip().lower():
        return None
    with db.connection() as conn:
        project = _project(conn, slug)
        if project is None or str(project["id"]) != principal.project_id:
            return None
        member = conn.execute("SELECT role FROM project_members WHERE project_id = %s AND user_id = %s",
                              (project["id"], principal.user.id)).fetchone()
    if member is None:
        return None
    return GitAccess(str(project["id"]), slug, member["role"], user_id=principal.user.id,
                     username=principal.user.username, token_id=principal.token_id)


def by_personal_token(slug: str, token: str) -> GitAccess | None:
    """None for an invalid token; ``NoSuchRepository`` when a valid one does not reach this project."""
    found = git_tokens.owner_of(token)
    if found is None:
        return None
    user, token_id = found
    with db.connection() as conn:
        row = conn.execute("SELECT p.id, m.role FROM projects p JOIN project_members m ON m.project_id = p.id"
                           " WHERE p.slug = %s AND m.user_id = %s", (slug, user.id)).fetchone()
    if row is None:
        raise NoSuchRepository(slug)
    return GitAccess(str(row["id"]), slug, row["role"], user_id=user.id, username=user.username,
                     token_id=token_id)


def resolve(slug: str, authorization: str | None, path_token: str | None) -> GitAccess | None:
    """Access for a request, None (caller answers 401) or ``NoSuchRepository`` (404)."""
    if path_token:
        return by_share_token(slug, path_token)
    creds = parse_basic(authorization)
    if creds is None or not creds[1]:
        return None
    if git_tokens.is_git_token(creds[1]):
        return by_personal_token(slug, creds[1])
    if creds[0] == "share":
        return by_share_token(slug, creds[1])
    return by_agent_token(slug, creds[0], creds[1])


def audit(access: GitAccess, tool: str, status: str, detail: dict | None = None) -> None:
    """One ``audit_log`` row per git service call (never fails the request)."""
    info = {"slug": access.slug, "role": access.role, "share_link_id": access.share_link_id, **(detail or {})}
    try:
        with db.connection() as conn:
            conn.execute(
                "INSERT INTO audit_log (user_id, token_id, tool, project_id, status, detail)"
                " VALUES (%s, %s, %s, %s, %s, %s::jsonb)",
                (access.user_id, access.token_id, audit_log.clean_text(tool, 200), access.project_id,
                 audit_log.clean_text(status, 100), json.dumps(audit_log.clean_detail(info))),
            )
    except Exception:  # noqa: BLE001
        log.exception("git audit row failed for project %s", access.project_id)
