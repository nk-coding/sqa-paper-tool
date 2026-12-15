"""Admin overview of every project's resource demands (admin only, ``sqa_papers.admin_usage``)."""

from fastapi import APIRouter, Depends

from ... import admin_usage, db
from ..deps import require_admin

router = APIRouter(prefix="/admin/projects", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/usage")
def projects_usage() -> dict:
    """Storage, git, model tokens, compiles and agent traffic per project; a project appears only as
    a three-character title prefix and its owner."""
    with db.connection() as conn:
        return admin_usage.overview(conn)
