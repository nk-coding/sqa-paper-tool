"""Bridge to stream B's live documents (``sqa_papers.ydocs``), imported lazily.

Text content of text files goes only through ``ydocs.service``; this module keeps the import
in one place so the rest of ``projects`` loads even where ydocs is unavailable.
"""

from __future__ import annotations

from typing import Any


def service() -> Any:
    from ..ydocs import service as ydoc_service

    return ydoc_service


def make_actor(origin: str, user_id: str | None = None, token_id: str | None = None,
               share_link_id: str | None = None) -> Any:
    """A ``ydocs.Actor`` (B defines it in ``sqa_papers.ydocs`` or ``sqa_papers.ydocs.service``)."""
    try:
        from ..ydocs import Actor
    except ImportError:
        Actor = service().Actor  # noqa: N806 - class lookup
    return Actor(origin=origin, user_id=user_id, token_id=token_id, share_link_id=share_link_id)


def system_actor() -> Any:
    return make_actor("system")


def create_text(conn, file_id: str, text: str, actor) -> None:
    service().create_text(conn, file_id, text, actor)


def read_text(conn, file_id: str) -> str:
    return service().read_text(conn, file_id)


def replace_text(conn, file_id: str, text: str, actor) -> int | None:
    return service().replace_text(conn, file_id, text, actor)
