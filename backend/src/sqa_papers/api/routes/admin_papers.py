"""Re-analysis of a paper's current file (admin only, ``sqa_papers.ingest.reanalysis``).

An operator's repair tool, not a project capability (docs/develop/ingest.md, "Re-analysing a file"):
answers carry ids, states and counts, never a paper's title or text.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from ... import db
from ...ingest import reanalysis
from ..deps import require_admin

router = APIRouter(prefix="/admin/papers", tags=["admin"], dependencies=[Depends(require_admin)])


@router.post("/{paper_id}/reanalyse", status_code=202)
def reanalyse(paper_id: UUID) -> dict:
    """Queue a re-analysis of the paper's current file (or name the one already queued or running)."""
    with db.connection() as conn:
        try:
            return reanalysis.start(conn, str(paper_id))
        except reanalysis.ReanalysisError as exc:
            raise HTTPException(404, str(exc)) from exc


@router.get("/reanalyses/{job_id}")
def reanalysis_status(job_id: int) -> dict:
    """State of a re-analysis job; once done, how the evidence of the file followed (counts)."""
    with db.connection() as conn:
        found = reanalysis.status(conn, job_id)
    if found is None:
        raise HTTPException(404, "re-analysis not found")
    return found
