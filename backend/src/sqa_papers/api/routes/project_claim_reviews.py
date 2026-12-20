"""Verifying claims (docs/develop/claim-verification.md): the Verify queue (viewer), a person's
verdict on a claim (``PUT …/claims/{id}/review``: signed-in members ≥ commenter only — never agent
tokens, share-link guests or the project chat agent), the link checker on demand (internal: members
only, it may read confidential papers; ``hourly_limits.USER_MODEL_CALLS_PER_HOUR`` per user), queueing
a sweep (commenters; a share link's holders together at most ``hourly_limits.LINK_CHECKS_PER_HOUR``
an hour, ADR 3 §10) and "needs evidence" marks (``writing.statements``): members ≥ commenter and agent
tokens set and remove them, share-link guests do neither.

External callers read the queue with their claim view (``claims.views``): share-link guests without
confidential evidence, item text or checker rationale; agent tokens with all evidence, text only of
non-confidential papers and the rationale of claims without confidential evidence."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from ... import db, hourly_limits, llm_usage
from ...api.errors import api_error
from ...writing import claims, link_check, review, statements, verify_queue
from ...writing.deps import COMMENTER, VIEWER, Range, access_errors
from ...writing.project import Who

router = APIRouter(prefix="/projects/{project_id}", tags=["writing"])


class MarkBody(Range):
    note: str = Field(default="", max_length=statements.MAX_NOTE)


class ReviewBody(BaseModel):
    state: str = Field(pattern="^(unverified|verified|rejected)$")
    note: str | None = Field(default=None, max_length=review.MAX_NOTE)
    # The claim fingerprint the person reviewed (``claim.fingerprint``); required to verify or reject,
    # 409 ``moved`` when the claim changed since (ADR 3 §6).
    fingerprint: str | None = Field(default=None, max_length=64)


def _internal_only(who: Who) -> None:
    """Members only, each within ``hourly_limits.USER_MODEL_CALLS_PER_HOUR`` synchronous model calls."""
    if who.is_external:
        raise api_error(403, "the checker runs for members only; agents use request_claim_check", "forbidden")
    with access_errors(), db.connection() as conn:
        hourly_limits.take_model_call(conn, str(who.user_id))


_FILTER = "^(" + "|".join(verify_queue.FILTERS) + ")$"
_GROUP = "^(none|[0-9a-fA-F-]{36})$"


@router.get("/verify")
def verify_queue_route(filter: str = Query(default="all", pattern=_FILTER),
                       path: str | None = Query(default=None, max_length=1000),
                       ids: list[UUID] | None = Query(default=None, max_length=verify_queue.MAX_IDS),
                       group: str | None = Query(default=None, pattern=_GROUP),
                       who: Who = Depends(VIEWER)) -> dict:
    """The queue; with ``ids`` only those claims/statements (an update after events), counts exact;
    ``group`` (a validation group id or ``none``) limits items and counts to one group."""
    with access_errors(), db.connection() as conn:
        return verify_queue.queue(conn, who.project_id, **claims.views(who), flt=filter, path=path,
                                  ids=None if ids is None else [str(i) for i in ids], group=group)


@router.put("/claims/{claim_id}/review")
def set_review(claim_id: UUID, body: ReviewBody, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        review.set_review(conn, who, str(claim_id), body.state, body.note, body.fingerprint)
        return claims.get_claim(conn, who.project_id, str(claim_id), **claims.views(who))


@router.get("/claims/{claim_id}/review/history")
def review_history(claim_id: UUID, who: Who = Depends(VIEWER)) -> list[dict]:
    with access_errors(), db.connection() as conn:
        return review.history(conn, who.project_id, str(claim_id))


@router.post("/claims/{claim_id}/check")
def check_claim(claim_id: UUID, who: Who = Depends(COMMENTER)) -> dict:
    """"Check again now" (margin card, Verify view): the checker judges the claim at once and the claim
    comes back with its new ``check``. A claim whose sentence is gone has nothing to judge (409)."""
    _internal_only(who)
    with access_errors(), llm_usage.attribute(who.project_id, who.user_id, "claim_check"):
        with db.connection() as conn:
            claims.claim_row(conn, who.project_id, str(claim_id))
        if link_check.check_claim(who.project_id, str(claim_id)) is None:
            raise api_error(409, "The sentence of this claim is no longer in the text: re-attach it first.",
                            "orphaned")
        with db.connection() as conn:
            return claims.get_claim(conn, who.project_id, str(claim_id))


@router.post("/verify/check", status_code=202)
def check_project(who: Who = Depends(COMMENTER)) -> dict:
    """Queue a check of every claim whose sentence or evidence changed since its last check. A share
    link's guests may too, counted against the link's hourly allowance (a sweep already queued is free)."""
    with access_errors(), db.connection() as conn:
        job_id = link_check.enqueue(who.project_id, conn=conn)
        if job_id is not None and who.share_link_id:  # refused: the transaction drops the job again
            hourly_limits.take_link(conn, hourly_limits.LINK_CHECK, who.share_link_id,
                                    hourly_limits.LINK_CHECKS_PER_HOUR, "claim checks")
        return {"job_id": job_id}


@router.post("/claims/{claim_id}/check/proposal/dismiss")
def dismiss_proposal(claim_id: UUID, who: Who = Depends(COMMENTER)) -> dict:
    """Drop the checker's proposed evidence; it is not proposed again (adding it is add-evidence)."""
    with access_errors(), db.connection() as conn:
        return link_check.dismiss_proposal(conn, who, str(claim_id))


@router.post("/statements", status_code=201)
def mark_needs_evidence(body: MarkBody, who: Who = Depends(COMMENTER)) -> dict:
    """Mark a passage as needing evidence; listed in Verify until claims with evidence cover it."""
    with access_errors(), db.connection() as conn:
        return statements.mark(conn, who, **body.anchor_args(), note=body.note)


@router.delete("/statements/{statement_id}", status_code=204)
def remove_needs_evidence(statement_id: UUID, who: Who = Depends(COMMENTER)) -> None:
    """Remove a mark (the text stays)."""
    with access_errors(), db.connection() as conn:
        statements.remove(conn, who, str(statement_id))
