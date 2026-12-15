"""FastAPI glue for the writing routes: A's project gate and uniform errors.

``require(min_role)`` wraps A's ``projects.access.project_viewer(min_role)`` (the auth gate: session,
share token or agent token) and hands the route a :class:`~.project.Who`. The dependency objects
are cached per role, so tests can replace them with ``app.dependency_overrides[require(role)]``.
Without stream A installed the routes answer 503 behind the session gate.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from uuid import UUID

from fastapi import Depends
from pydantic import BaseModel, Field

from ..access.common import AccessError
from ..api.deps import User, current_user
from ..api.errors import api_error
from .project import Who

_CACHE: dict[str, Callable[..., Who]] = {}


def _unavailable(user: User = Depends(current_user)) -> None:
    raise api_error(503, "projects are not available", "unavailable")


def _gate(min_role: str) -> Callable:
    try:
        return importlib.import_module("sqa_papers.projects.access").project_viewer(min_role)
    except (ImportError, AttributeError):
        return _unavailable


def require(min_role: str) -> Callable[..., Who]:
    if min_role not in _CACHE:
        gate = _gate(min_role)

        def dependency(viewer=Depends(gate)) -> Who:
            return Who.of(viewer)

        dependency.__name__ = f"project_{min_role}"
        _CACHE[min_role] = dependency
    return _CACHE[min_role]


VIEWER = require("viewer")
COMMENTER = require("commenter")
EDITOR = require("editor")


@contextmanager
def access_errors() -> Iterator[None]:
    """``AccessError`` → the uniform JSON error (raise it outside ``db.connection`` to keep work)."""
    try:
        yield
    except AccessError as exc:
        err = api_error(exc.status, exc.detail, exc.code)
        if getattr(exc, "retry_after", None):  # hourly_limits.LimitExceeded
            err.headers = {"Retry-After": str(exc.retry_after)}
        raise err from exc


class Range(BaseModel):
    """A text range: offsets ``start``/``end`` or the browser's ``rel_start``/``rel_end`` (base64)."""

    file_id: UUID
    start: int | None = Field(default=None, ge=0)
    end: int | None = Field(default=None, ge=0)
    rel_start: str | None = Field(default=None, max_length=4096)
    rel_end: str | None = Field(default=None, max_length=4096)

    def anchor_args(self) -> dict:
        return {"file_id": str(self.file_id), "start": self.start, "end": self.end,
                "rel_start": self.rel_start, "rel_end": self.rel_end}
