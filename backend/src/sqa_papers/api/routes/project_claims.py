"""Claims: passages linked to evidence items of library papers. Reading, ``scan`` and ``context``
(what a new claim on a range defaults to): viewer; creating, editing, evidence, verification and
suggestions of evidence: commenter; re-attaching (``PUT …/{claim_id}/anchor``) and deleting: editor.

Share-link guests and agent tokens see and attach evidence of all of the project's papers,
confidential ones included (ADR 10). Guests get no library text (addresses and locators only); agent
tokens get item text only for non-confidential ones here (``claims.views``; confidential text comes
budget-charged through ``list_project_claims``). No external caller gets the legacy verdict or the
uncapped internal verification."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from ... import db, hourly_limits, llm_usage
from ...api.errors import api_error
from ...writing import claim_check, claims
from ...writing.deps import COMMENTER, EDITOR, VIEWER, Range, access_errors
from ...writing.project import Who

router = APIRouter(prefix="/projects/{project_id}/claims", tags=["writing"])


class EvidenceRef(BaseModel):
    """A paper item (``paper`` = ref or id, ``item_key``; or the address ``ref#key``) or a source span
    (``paper`` = ``src:<key>[@<version>][#<selector>]`` or ``file:<path>#<selector>``)."""

    paper: str = Field(min_length=1, max_length=1000)
    item_key: str | None = Field(default=None, max_length=200)
    note: str = Field(default="", max_length=2000)


class ClaimCreate(Range):
    kind: str | None = None
    cite_keys: list[str] | None = Field(default=None, max_length=100)
    note: str = Field(default="", max_length=5000)
    evidence: list[EvidenceRef] = Field(default_factory=list, max_length=50)


class ClaimPatch(BaseModel):
    """Kind, cite keys and note. The checker's ``status`` is written only by the checker job (ADR 3 §6):
    a body naming it (or any other field) is refused with 422."""

    model_config = ConfigDict(extra="forbid")

    kind: str | None = None
    cite_keys: list[str] | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=5000)


def _internal_only(who: Who) -> None:
    """Verification and evidence search run uncapped and may use confidential papers: not for
    agent tokens or share-link guests (agents have ``verify_claim`` / ``search_paper``, capped and
    budgeted). Members get ``hourly_limits.USER_MODEL_CALLS_PER_HOUR`` synchronous model calls."""
    if who.is_external:
        raise api_error(403, "not available to agent tokens or guests; use verify_claim / search_paper",
                        "forbidden")
    with access_errors(), db.connection() as conn:
        hourly_limits.take_model_call(conn, str(who.user_id))


@router.get("")
def list_claims(file_id: UUID | None = None, who: Who = Depends(VIEWER)) -> list[dict]:
    with access_errors(), db.connection() as conn:
        return claims.list_claims(conn, who.project_id, file_id=str(file_id) if file_id else None,
                                  **claims.views(who))


@router.get("/scan")
def scan(who: Who = Depends(VIEWER)) -> list[dict]:
    with access_errors(), db.connection() as conn:
        return claims.scan(conn, who.project_id)


@router.get("/context")
def claim_context(file_id: UUID, start: int = Query(ge=0), end: int = Query(ge=0),
                  who: Who = Depends(VIEWER)) -> dict:
    with access_errors(), db.connection() as conn:
        return claims.context(conn, who.project_id, str(file_id), start, end)


@router.post("", status_code=201)
def create_claim(body: ClaimCreate, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return claims.create(conn, who, kind=body.kind, note=body.note, cite_keys=body.cite_keys,
                             evidence_refs=[e.model_dump() for e in body.evidence], **body.anchor_args())


@router.put("/{claim_id}/anchor")
def reattach_claim(claim_id: UUID, body: Range, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        return claims.reattach(conn, who, str(claim_id), **body.anchor_args())


@router.patch("/{claim_id}")
def patch_claim(claim_id: UUID, body: ClaimPatch, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        return claims.update(conn, who, str(claim_id), body.model_dump(exclude_none=True))


@router.delete("/{claim_id}", status_code=204)
def delete_claim(claim_id: UUID, who: Who = Depends(EDITOR)) -> None:
    """Soft delete (editors; the review log stays)."""
    with access_errors(), db.connection() as conn:
        claims.delete(conn, who, str(claim_id))


@router.post("/{claim_id}/evidence", status_code=201)
def add_evidence(claim_id: UUID, body: EvidenceRef, who: Who = Depends(COMMENTER)) -> dict:
    with access_errors(), db.connection() as conn:
        claims.add_evidence(conn, who, str(claim_id), body.paper, body.item_key, body.note)
        return claims.get_claim(conn, who.project_id, str(claim_id), **claims.views(who))


@router.delete("/{claim_id}/evidence", status_code=204)
def remove_evidence_by_address(claim_id: UUID, address: str = Query(min_length=1, max_length=1000),
                               who: Who = Depends(COMMENTER)) -> None:
    """Remove the evidence item ``address`` names: ``ref#key`` or a source address (any version)."""
    with access_errors(), db.connection() as conn:
        claims.remove_evidence_item(conn, who, str(claim_id), address)


@router.delete("/{claim_id}/evidence/{paper_id}/{item_key}", status_code=204)
def remove_evidence(claim_id: UUID, paper_id: UUID, item_key: str,
                    who: Who = Depends(COMMENTER)) -> None:
    with access_errors(), db.connection() as conn:
        claims.remove_evidence(conn, who, str(claim_id), str(paper_id), item_key)


@router.post("/{claim_id}/verify")
def verify_claim(claim_id: UUID, who: Who = Depends(COMMENTER)) -> dict:
    _internal_only(who)
    with access_errors(), llm_usage.attribute(who.project_id, who.user_id, "claim_verify"):
        return claim_check.run(who.project_id, str(claim_id))


@router.post("/{claim_id}/suggest-evidence")
def suggest_evidence(claim_id: UUID, who: Who = Depends(COMMENTER)) -> list[dict]:
    _internal_only(who)
    with access_errors(), llm_usage.attribute(who.project_id, who.user_id, "claim_suggest_evidence"):
        return claim_check.suggest(who.project_id, str(claim_id))
