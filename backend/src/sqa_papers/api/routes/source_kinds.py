"""The source kinds this server can resolve (ADR 2 §1): the frontend offers an add action (for example
*Add link* for ``web``) only once the kind's resolver is registered (``sources.resolve.register``)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from ...sources import resolve
from ..deps import current_user

router = APIRouter(prefix="/source-kinds", tags=["sources"], dependencies=[Depends(current_user)])


@router.get("")
def source_kinds() -> dict:
    return {"kinds": resolve.kinds()}
