"""Finding the passages of a cited work (ADR 12 §6, ``writing.cited_quotes``): from a citation marker of
an analysed paper, add the work it names (when the project lacks it) and search it for what backs the
citing sentence; for a claim the passages become evidence proposals, accepted by linking them as
evidence (``POST …/claims/{id}/evidence``) or dismissed here.

Starting a search may add a paper: editors (agent tokens with write scope: ``find_cited_quotes``),
never share-link guests. Reading a search: members and tokens. Dismissing a proposal: commenters, like
removing evidence.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ... import db
from ...access.common import jsonable
from ...api.errors import api_error
from ...writing import cited_quotes
from ...writing.deps import COMMENTER, EDITOR, VIEWER, access_errors
from ...writing.project import Who

router = APIRouter(prefix="/projects/{project_id}", tags=["related work"])


class QuotesBody(BaseModel):
    sentence: str = Field(min_length=1, max_length=200)
    claim_id: UUID | None = None


def _no_guests(who: Who) -> None:
    if who.is_guest:
        raise api_error(403, "share-link guests read no paper content", "forbidden")


@router.post("/papers/{paper_id}/references/{ref_key}/quotes", status_code=201)
def find_quotes(paper_id: UUID, ref_key: str, body: QuotesBody, who: Who = Depends(EDITOR)) -> dict:
    """Start a search: ``{search, paper, added}``; ``search.status`` is ``running`` or ``waiting`` (the
    cited work has no analysed PDF yet; the requester is notified once it ran)."""
    _no_guests(who)
    with access_errors(), db.connection() as conn:
        return jsonable(cited_quotes.request(conn, who, who.project_id, str(paper_id), body.sentence, ref_key,
                                             str(body.claim_id) if body.claim_id else None))


@router.get("/quote-searches/{search_id}")
def quote_search(search_id: int, who: Who = Depends(VIEWER)) -> dict:
    _no_guests(who)
    with access_errors(), db.connection() as conn:
        return jsonable(cited_quotes.view(cited_quotes.get(conn, who.project_id, search_id)))


@router.post("/claims/{claim_id}/proposals/{proposal_id}/dismiss", status_code=204)
def dismiss_proposal(claim_id: UUID, proposal_id: int, who: Who = Depends(COMMENTER)) -> None:
    _no_guests(who)
    with access_errors(), db.connection() as conn:
        cited_quotes.dismiss(conn, who.project_id, str(claim_id), proposal_id)
