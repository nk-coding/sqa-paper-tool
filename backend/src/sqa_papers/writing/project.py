"""Project membership and file lookups shared by routes, the project chat and agent tools.

Reads ``projects`` / ``project_members`` / ``project_files`` directly (schema 005 is final);
text content comes from B's ``ydocs.service.read_text``.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from ..access.common import AccessError, is_external, is_guest, origin_of
from . import _ext

ROLE_ORDER = ("viewer", "commenter", "editor", "owner")
BIB_GENERATED = "sqa-refs"


@dataclass(frozen=True)
class Who:
    """Who acts on a project (from A's ``ProjectViewer``, a chat owner or an agent token)."""

    project_id: str
    role: str
    user_id: str | None = None
    token_id: str | None = None
    share_link_id: str | None = None
    guest_name: str | None = None
    origin: str = "user"  # ydoc_updates.origin of edits made by this actor (``access.common.origin_of``)

    @classmethod
    def of(cls, viewer: Any) -> Who:
        user = getattr(viewer, "user", None)
        user_id = str(user.id) if user is not None else None
        token_id = getattr(viewer, "token_id", None)
        link = getattr(viewer, "share_link_id", None)
        return cls(project_id=str(viewer.project_id), role=viewer.role, user_id=user_id, token_id=token_id,
                   share_link_id=link, guest_name=getattr(viewer, "guest_name", None),
                   origin=origin_of(token_id, link, user_id))

    @property
    def is_external(self) -> bool:
        """Agent tokens, share-link visitors (signed in or not) and anonymous callers
        (``access.common.is_external``): library item text reaches them only through the capped,
        budgeted, audited agent tools, and they get none of the uncapped internal checks."""
        return is_external(self.token_id, self.share_link_id, self.user_id)

    @property
    def is_guest(self) -> bool:
        """A share-link visitor, signed in or not: reads no paper content (no item text, reader or
        excerpts) and changes no papers, sources or groups; sees confidential papers exist like everyone
        (ADR 10)."""
        return is_guest(self.token_id, self.share_link_id, self.user_id)

    @property
    def is_person(self) -> bool:
        """A signed-in project member acting in person: not a token, not a share-link visitor and not
        the project chat agent (``origin='agent'``). Only people verify, dismiss and sign off."""
        return not self.is_external and self.origin == "user"

    def can(self, min_role: str) -> bool:
        return role_rank(self.role) >= role_rank(min_role)

    def require(self, min_role: str) -> None:
        if not self.can(min_role):
            raise AccessError(f"This needs the project role {min_role!r}.", "forbidden", 403)

    def actor(self) -> Any:
        return _ext.actor(self.origin, self.user_id, self.token_id, self.share_link_id)


def role_rank(role: str | None) -> int:
    return ROLE_ORDER.index(role) if role in ROLE_ORDER else -1


def role_of(conn, project_id: str, user_id: str | None) -> str | None:
    if not user_id:
        return None
    row = conn.execute("SELECT role FROM project_members WHERE project_id = %s AND user_id = %s",
                       (str(project_id), str(user_id))).fetchone()
    return row["role"] if row else None


def require_member(conn, project_id: str, user_id: str | None, min_role: str = "viewer") -> str:
    """The member's role; non-members get ``not_found`` (no existence oracle), too-low roles 403."""
    role = role_of(conn, project_id, user_id)
    if role is None:
        raise AccessError("Project not found", "not_found", 404)
    if role_rank(role) < role_rank(min_role):
        raise AccessError(f"This needs the project role {min_role!r} (you are {role}).", "forbidden", 403)
    return role


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


def find_project(conn, ident: str) -> dict | None:
    """A project by uuid or slug."""
    ident = str(ident or "").strip()
    col = "id" if _is_uuid(ident) else "slug"
    return conn.execute(f"SELECT id, slug, title, main_path, engine, archived, updated_at FROM projects "
                        f"WHERE {col} = %s AND deleted_at IS NULL", (ident,)).fetchone()


def member_projects(conn, user_id: str) -> list[dict]:
    return conn.execute(
        "SELECT p.id, p.slug, p.title, m.role, p.main_path, p.engine, p.archived, p.updated_at "
        "FROM project_members m JOIN projects p ON p.id = m.project_id WHERE m.user_id = %s "
        "ORDER BY p.updated_at DESC", (str(user_id),)).fetchall()


_FILE_COLS = "id, project_id, path, kind, generated, size, updated_at"


def files(conn, project_id: str, kind: str | None = None) -> list[dict]:
    sql = f"SELECT {_FILE_COLS} FROM project_files WHERE project_id = %s"
    params: list = [str(project_id)]
    if kind:
        sql += " AND kind = %s"
        params.append(kind)
    return conn.execute(sql + " ORDER BY path", params).fetchall()


def file_by_path(conn, project_id: str, path: str) -> dict | None:
    return conn.execute(f"SELECT {_FILE_COLS} FROM project_files WHERE project_id = %s AND path = %s",
                        (str(project_id), str(path or "").strip().lstrip("/"))).fetchone()


def text_file(conn, project_id: str, file_id: str | None = None, path: str | None = None) -> dict:
    """A text file of the project by id or path, else ``not_found``."""
    if file_id is not None:
        row = conn.execute(f"SELECT {_FILE_COLS} FROM project_files WHERE project_id = %s AND id = %s",
                           (str(project_id), str(file_id))).fetchone() if _is_uuid(str(file_id)) else None
    else:
        row = file_by_path(conn, project_id, path or "")
    if not row or row["kind"] != "text":
        raise AccessError(f"Text file {path or file_id!r} not found in this project", "not_found", 404)
    return row


def read_text(conn, file_id: str) -> str:
    return _ext.ydocs().read_text(conn, str(file_id))


def tex_files(conn, project_id: str) -> list[dict]:
    return [f for f in files(conn, project_id, "text") if f["path"].lower().endswith((".tex", ".ltx"))]


def user_bib_files(conn, project_id: str) -> list[dict]:
    return [f for f in files(conn, project_id, "text")
            if f["path"].lower().endswith(".bib") and not f["generated"]]


def require_writable(row: dict) -> None:
    if row.get("generated"):
        raise AccessError(f"{row['path']} is generated and read-only.", "read_only", 409)
