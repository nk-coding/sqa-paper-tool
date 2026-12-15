"""Recent flips of the confidential flag (ADR 3 §3): the owner's view in the project settings.

Owners only, people only (no tokens, no share-link guests). The rows come from ``audit_log``
(``projects.confidentiality.recent``)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ... import db
from ...projects import confidentiality
from ...projects.access import ProjectViewer, project_viewer

router = APIRouter(prefix="/projects/{project_id}", tags=["projects"])

OWNER = project_viewer("owner", tokens_ok=False, guests_ok=False)


@router.get("/confidentiality-changes")
def confidentiality_changes(viewer: ProjectViewer = Depends(OWNER)) -> list[dict]:
    """The latest flips, newest first: ``[{at, kind, id, label, confidential, by}]``."""
    with db.connection() as conn:
        return confidentiality.recent(conn, viewer.project_id)
