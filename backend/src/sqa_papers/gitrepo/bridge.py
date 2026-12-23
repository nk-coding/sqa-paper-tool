"""Lazy access to the modules of other streams (projects, ydocs, writing, anchors).

They are imported at call time so the git bridge loads (and its tests can stub them)
whether or not the other modules exist yet. ``optional`` returns None for a missing module;
``required`` raises a clear error.
"""

from __future__ import annotations

import importlib
import logging
from types import ModuleType

log = logging.getLogger(__name__)


def optional(name: str) -> ModuleType | None:
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as exc:
        if exc.name and name.startswith(exc.name):
            return None
        raise


def required(name: str) -> ModuleType:
    module = optional(name)
    if module is None:
        raise RuntimeError(f"{name} is not available")
    return module


def ydocs():
    return required("sqa_papers.ydocs.service")


def store():
    return required("sqa_papers.projects.store")


def make_actor(origin: str, user_id: str | None = None):
    """``ydocs.Actor`` (looked up in ``ydocs.service`` first, then the package)."""
    for name in ("sqa_papers.ydocs.service", "sqa_papers.ydocs"):
        module = optional(name)
        actor = getattr(module, "Actor", None) if module else None
        if actor is not None:
            return actor(origin=origin, user_id=str(user_id) if user_id else None)
    raise RuntimeError("sqa_papers.ydocs.Actor is not available")


def publish(conn, project_id, kind: str, data: dict) -> None:
    """Project event (SSE) if the events module exists; never fails the caller."""
    events = optional("sqa_papers.projects.events")
    if events is None:
        return
    try:
        events.publish(conn, str(project_id), kind, data)
    except Exception:  # noqa: BLE001 - an event is a hint for live clients, not part of the change
        log.exception("publishing %s event failed", kind)


def export_claims(conn, project_id) -> bytes | None:
    sidecar = optional("sqa_papers.writing.sidecar")
    fn = getattr(sidecar, "export_claims", None) if sidecar else None
    return fn(conn, str(project_id)) if fn else None


def import_claims(conn, project_id, data: bytes, user_id: str | None = None,
                  base: bytes | None = None) -> bool:
    """Apply a pushed sidecar; ``base`` is the sidecar of the commit the push builds on."""
    sidecar = optional("sqa_papers.writing.sidecar")
    fn = getattr(sidecar, "import_claims", None) if sidecar else None
    if fn is None:
        return False
    fn(conn, str(project_id), data, user_id=user_id, base=base)
    return True


def settle(conn, project_id, user_id: str | None) -> None:
    """Main file, engine and managed bibliography after a push (``projects.latex_import.settle``)."""
    module = optional("sqa_papers.projects.latex_import")
    if module is not None:
        module.settle(conn, str(project_id), str(user_id) if user_id else None)


def reanchor(conn, project_id) -> dict | None:
    anchors = optional("sqa_papers.anchors")
    fn = getattr(anchors, "reanchor_project", None) if anchors else None
    return fn(conn, str(project_id)) if fn else None
