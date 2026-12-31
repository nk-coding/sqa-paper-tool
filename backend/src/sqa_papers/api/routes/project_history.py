"""Git state, history, diffs, file at commit, restore and named versions of a project.

Gated by ``projects.access.project_viewer(min_role)`` (stream A). While that module is
missing, every route answers 503 through a fallback gate (still closed by default).
"""

from __future__ import annotations

from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from ... import db
from ...config import settings
from ...gitrepo import bridge, history, rewrite, snapshot
from ...gitrepo import repo as repo_mod
from ...projects.paths import is_text_name, mime_for
from ..errors import api_error

router = APIRouter(prefix="/projects/{project_id}", tags=["project-history"])


def _unavailable() -> None:
    raise HTTPException(503, detail={"detail": "project access is not available", "code": "unavailable"})


_unavailable.__auth_gate__ = True  # type: ignore[attr-defined]


def gate(min_role: str):
    access = bridge.optional("sqa_papers.projects.access")
    return access.project_viewer(min_role) if access is not None else _unavailable


VIEWER, EDITOR = gate("viewer"), gate("editor")

# Served inline on the app origin; everything else that is not inert text is an attachment.
INLINE_MIMES = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf"})
TEXT_MIMES = frozenset({"text/plain", "text/x-tex", "text/x-bibtex", "text/markdown", "text/csv",
                        "application/json"})


def file_response(data: bytes, path: str, mime: str | None, *, text: bool) -> Response:
    """Project file bytes served on the app origin without letting them run script there: text inline
    as an inert text type (else ``text/plain``), PNG/JPEG/GIF/WebP/PDF inline, SVG (``<img>`` still
    renders it) and anything else as an attachment; always ``nosniff`` and ``CSP: sandbox``.
    Shared with the live raw route (``project_files``)."""
    mime = (mime or "").split(";", 1)[0].strip().lower()
    inline = True
    if mime == "image/svg+xml":
        inline = False
    elif text:
        mime = f"{mime if mime in TEXT_MIMES else 'text/plain'}; charset=utf-8"
    elif mime not in INLINE_MIMES:
        mime, inline = "application/octet-stream", False
    name = quote(path.rsplit("/", 1)[-1])
    return Response(data, media_type=mime, headers={
        "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename*=UTF-8''{name}",
        "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox",
        "Cache-Control": "private, no-cache"})


def _user_id(viewer) -> str | None:
    user = getattr(viewer, "user", None)
    return user.id if user is not None else None


def _commit(project_id: UUID, sha: str) -> tuple:
    repo = repo_mod.ensure(project_id)
    full = repo_mod.verify_commit(repo, sha)
    if full is None:
        raise api_error(404, "no such commit")
    return repo, full


class RestoreBody(BaseModel):
    paths: list[str] | None = None


class VersionBody(BaseModel):
    # One line of printable text: a newline would add trailers to the server-made commit (ADR 3 §9).
    label: str = Field(default="", max_length=200, pattern=r"^[^\x00-\x1f\x7f-\x9f\u2028\u2029]*$")


@router.get("/git")
def git_info(project_id: UUID, viewer=Depends(VIEWER)) -> dict:
    """Clone URL and state; ``first_push``: a plain push may still bring any history; ``replaced``: what
    force pushes replaced (owners)."""
    with db.connection() as conn:
        first_push = viewer.role in ("editor", "owner") and rewrite.untouched(conn, str(project_id))
        row = conn.execute(
            "SELECT p.slug, p.git_head, p.dirty_at, p.git_synced_upto < coalesce((SELECT max(y.id)"
            " FROM ydoc_updates y JOIN project_files f ON f.id = y.file_id WHERE f.project_id = p.id), 0)"
            " AS behind FROM projects p WHERE p.id = %s",
            (str(project_id),),
        ).fetchone()
    if row is None:
        raise api_error(404, "no such project")
    repo = repo_mod.ensure(project_id)
    at = None
    if row["git_head"]:
        at = history.git.text(repo, "show", "-s", "--format=%cI", row["git_head"]) or None
    base = f"{settings.public_base_url}/git"
    return {"clone_url": f"{base}/{row['slug']}.git",
            "clone_url_share_hint": f"{base}/s/<share-token>/{row['slug']}.git",
            "head": row["git_head"], "dirty": bool(row["dirty_at"] or row["behind"]),
            "last_snapshot_at": at, "first_push": first_push,
            "replaced": history.replaced(repo) if viewer.role == "owner" else []}


@router.get("/history")
def list_history(project_id: UUID, limit: int = Query(50, ge=1, le=500), path: str | None = None,
                 skip: int = Query(0, ge=0, le=1_000_000), viewer=Depends(VIEWER)) -> list[dict]:
    from ...gitrepo import pushers

    repo = repo_mod.ensure(project_id)
    commits = history.log(repo, limit, path or None, skip=skip)
    with db.connection() as conn:  # pushed commits: their git authors are the pusher's claim (ADR 3 §9)
        return pushers.mark(commits, pushers.pushed_commits(conn, repo, str(project_id)))


@router.get("/history/{sha}/diff")
def commit_diff(project_id: UUID, sha: str, path: str | None = None,
                viewer=Depends(VIEWER)) -> dict:
    repo, full = _commit(project_id, sha)
    return history.diff(repo, full, path or None)


@router.get("/history/{sha}/files/{file_path:path}")
def file_at_commit(project_id: UUID, sha: str, file_path: str, viewer=Depends(VIEWER)) -> Response:
    repo, full = _commit(project_id, sha)
    data = repo_mod.file_at(repo, full, file_path)
    if data is None:
        raise api_error(404, "no such file at this commit")
    # The project's own table first: the system's (/etc/mime.types) differs between hosts and images.
    mime = mime_for(file_path, "text" if is_text_name(file_path) else "binary")
    text = history.is_text(data) and not (mime or "").startswith(("image/", "application/pdf"))
    return file_response(data, file_path, mime, text=text)


@router.post("/history/{sha}/restore")
def restore(project_id: UUID, sha: str, body: RestoreBody | None = None,
            viewer=Depends(EDITOR)) -> dict:
    _, full = _commit(project_id, sha)
    with db.connection() as conn:
        return history.restore(conn, project_id, full, (body.paths if body else None) or None,
                               _user_id(viewer))


@router.get("/versions")
def list_versions(project_id: UUID, viewer=Depends(VIEWER)) -> list[dict]:
    with db.connection() as conn:
        return history.list_versions(conn, project_id)


@router.post("/versions", status_code=201)
def create_version(project_id: UUID, body: VersionBody, viewer=Depends(EDITOR)) -> dict:
    with db.connection() as conn:
        try:
            return history.create_version(conn, project_id, body.label.strip(), _user_id(viewer))
        except LookupError as exc:
            raise api_error(409, str(exc), "empty") from exc


@router.post("/git/snapshot")
def snapshot_now(project_id: UUID, viewer=Depends(EDITOR)) -> dict:
    """Commit the live state now (also done automatically before every clone/fetch)."""
    with db.connection() as conn:
        sha = snapshot.snapshot(conn, project_id)
        head = conn.execute("SELECT git_head FROM projects WHERE id = %s", (str(project_id),)).fetchone()
    return {"committed": sha, "head": head["git_head"] if head else None}
