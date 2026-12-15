"""Uniform JSON errors: ``{"detail": "...", "code": "..."}``."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

DEFAULT_CODES = {
    400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
    409: "conflict", 413: "too_large", 422: "invalid", 429: "rate_limited",
}


def api_error(status: int, detail: str, code: str | None = None) -> HTTPException:
    """Raise-able error in the uniform shape."""
    return HTTPException(
        status, detail={"detail": detail, "code": code or DEFAULT_CODES.get(status, "error")}
    )


def _body(status: int, detail) -> dict:
    if isinstance(detail, dict) and "detail" in detail:
        return {"detail": detail["detail"], "code": detail.get("code") or DEFAULT_CODES.get(status, "error")}
    return {"detail": detail, "code": DEFAULT_CODES.get(status, "error")}


def install(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def _http(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(_body(exc.status_code, exc.detail), status_code=exc.status_code,
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # jsonable_encoder: a body refused for its content type comes back as raw bytes.
        return JSONResponse({"detail": jsonable_encoder(exc.errors()), "code": "invalid"}, status_code=422)
