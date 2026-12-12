"""Liveness/readiness (open)."""

from fastapi import APIRouter, Depends

from ... import __version__, db
from ..deps import public

router = APIRouter(tags=["health"], dependencies=[Depends(public)])


@router.get("/health")
def health() -> dict:
    ok = db.ping()
    return {"status": "ok" if ok else "degraded", "database": ok, "version": __version__}
