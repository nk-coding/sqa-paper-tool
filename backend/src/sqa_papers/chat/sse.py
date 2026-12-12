"""Server-Sent Events helper: ``data: <json>\\n\\n`` per event, terminated by ``data: [DONE]``."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Iterator
from typing import Any

from fastapi.responses import StreamingResponse

log = logging.getLogger(__name__)

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"}
DONE = "data: [DONE]\n\n"


def sse_event(event: Any) -> str:
    payload = event if isinstance(event, str) else json.dumps(event, ensure_ascii=False, default=str)
    return f"data: {payload}\n\n"


def _frames(gen: Iterable[Any]) -> Iterator[str]:
    try:
        for event in gen:
            yield sse_event(event)
    except Exception as exc:  # noqa: BLE001
        log.exception("SSE stream failed")
        yield sse_event({"type": "error", "detail": str(exc) or exc.__class__.__name__})
    yield DONE


def sse_response(gen: Iterable[Any]) -> StreamingResponse:
    """Stream events of a sync generator (run in Starlette's threadpool) as ``text/event-stream``."""
    return StreamingResponse(_frames(gen), media_type="text/event-stream", headers=SSE_HEADERS)
