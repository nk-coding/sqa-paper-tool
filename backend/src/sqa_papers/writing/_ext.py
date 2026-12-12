"""Lazy access to the services of other streams (contracts in docs/CONTRACTS-WRITING.md).

``importlib.import_module`` reads ``sys.modules`` first, so tests can swap a module in with
``monkeypatch.setitem(sys.modules, "sqa_papers.ydocs.service", fake)``.
"""

from __future__ import annotations

import importlib
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from types import ModuleType
from typing import Any

log = logging.getLogger(__name__)


def _mod(name: str) -> ModuleType:
    return importlib.import_module(f"sqa_papers.{name}")


def ydocs() -> ModuleType:
    """B: ``read_text``, ``replace_text``, ``apply_edits(expect=…)``, ``create_text``."""
    return _mod("ydocs.service")


def anchors() -> ModuleType:
    """B: ``create``, ``create_from_client``, ``resolve``, ``resolve_many``, ``to_json``."""
    return _mod("anchors")


def store() -> ModuleType:
    """A: ``create_text_file``, ``get_file_by_path``."""
    return _mod("projects.store")


def builds() -> ModuleType:
    """C: ``compile(conn_factory, project_id, viewer)``, ``latest(conn, project_id)``."""
    return _mod("builds.service")


def actor(origin: str, user_id: str | None = None, token_id: str | None = None,
          share_link_id: str | None = None) -> Any:
    """B's ``Actor`` (who caused a document update)."""
    for name in ("ydocs.service", "ydocs"):
        cls = getattr(_mod(name), "Actor", None)
        if cls is not None:
            return cls(origin=origin, user_id=user_id, token_id=token_id, share_link_id=share_link_id)
    raise ImportError("sqa_papers.ydocs.Actor is missing")


def project_viewer(project_id: str, role: str, user_id: str | None, token_id: str | None = None) -> Any:
    """A's ``ProjectViewer`` for a member acting outside a request (agent tools → compile)."""
    from .. import db
    from ..auth.models import user_from_row

    user = None
    if user_id:
        with db.connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
        user = user_from_row(row) if row else None
    cls = _mod("projects.access").ProjectViewer
    return cls(project_id=str(project_id), role=role, user=user, token_id=token_id)


def publish(conn, project_id: str, kind: str, data: dict) -> None:
    """A's project event (``comments``, ``claims``, ``suggestions``, ``refs``); best effort."""
    try:
        events = _mod("projects.events")
    except ImportError:
        log.debug("projects.events not available; %s event dropped", kind)
        return
    events.publish(conn, str(project_id), kind, data)


@contextmanager
def project_errors() -> Iterator[None]:
    """A's store errors (``projects.errors.ProjectError``: status, code, detail) → ``AccessError``."""
    from ..access.common import AccessError

    try:
        yield
    except AccessError:
        raise
    except Exception as exc:
        status, code = getattr(exc, "status", None), getattr(exc, "code", None)
        if not isinstance(status, int) or not isinstance(code, str):
            raise
        raise AccessError(str(getattr(exc, "detail", exc)), code, status) from exc
