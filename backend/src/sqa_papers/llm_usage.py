"""Token usage of every model call, one ``llm_usage`` row per completed request (migration 028).

The single places requests leave the process (``llm.chat_completion``, ``llm.vision_completion``,
``llm.embed``, ``llm.rerank``, the LangChain chat models of ``llm.make_llm`` through their callback,
``ingest.embed``) call :func:`record` with the provider's reported usage (OpenAI ``usage``, LangChain
``usage_metadata``). Who the call is for comes from :func:`attribute`, set by the unit of work
around it: a chat turn, a worker job, an agent tool call, a claim-check route. The outermost
attribution wins (a chat turn's tool calls stay ``chat``); inner ones only fill gaps.

Recording never touches the call: :func:`record` puts one row on a queue and returns; a daemon
thread inserts it. A failed insert is logged and dropped. A process that never opened the database
pool (offline unit tests) records nothing. Tests wait with :func:`flush`.
"""

from __future__ import annotations

import contextvars
import logging
import queue
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Attribution:
    project_id: str | None = None
    user_id: str | None = None
    kind: str | None = None


_NOBODY = Attribution()  # frozen, so a shared default is safe
_CURRENT: contextvars.ContextVar[Attribution] = contextvars.ContextVar("llm_usage", default=_NOBODY)
_QUEUE: queue.Queue[tuple] = queue.Queue(maxsize=10_000)
_WRITER_LOCK = threading.Lock()
_writer: threading.Thread | None = None
_last_warning = 0.0


@contextmanager
def attribute(project_id: Any = None, user_id: Any = None, kind: str | None = None) -> Iterator[None]:
    """Attribute the model calls inside the block (and in copies of this context). Fields an outer
    block already set are kept."""
    outer = _CURRENT.get()
    inner = replace(outer, project_id=outer.project_id or (str(project_id) if project_id else None),
                    user_id=outer.user_id or (str(user_id) if user_id else None), kind=outer.kind or kind)
    token = _CURRENT.set(inner)
    try:
        yield
    finally:
        _CURRENT.reset(token)


_PROJECT_OF = {
    "paper_id": "SELECT project_id FROM papers WHERE id = %s::uuid",
    "file_id": "SELECT p.project_id FROM paper_files f JOIN papers p ON p.id = f.paper_id"
               " WHERE f.id = %s::uuid",
}


def job_project(payload: dict) -> str | None:
    """The project a job works for: its ``project_id``, else the owner of its paper or paper file
    (``ingest_file``, ``describe_figures``). None when unknown; never raises."""
    if payload.get("project_id"):
        return str(payload["project_id"])
    try:
        from . import db

        for key, sql in _PROJECT_OF.items():
            if payload.get(key):
                with db.connection() as conn:
                    row = conn.execute(sql, (str(payload[key]),)).fetchone()
                return str(row["project_id"]) if row and row["project_id"] else None
    except Exception:  # noqa: BLE001 - attribution must not fail the job
        _warn("llm usage: project of a job not found")
    return None


@contextmanager
def for_job(kind: str, payload: dict) -> Iterator[None]:
    """Attribute a worker job's model calls to its project and user."""
    with attribute(job_project(payload), payload.get("user_id"), kind):
        yield


def current() -> Attribution:
    return _CURRENT.get()


def _int(value: Any) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def from_openai(body: Any) -> tuple[int, int]:
    """(prompt, completion) tokens from an OpenAI-compatible response body (chat, embeddings,
    rerank: ``usage.prompt_tokens`` / ``completion_tokens``, else ``total_tokens`` as prompt)."""
    usage = body.get("usage") if isinstance(body, dict) else None
    if not isinstance(usage, dict):
        return 0, 0
    prompt = usage.get("prompt_tokens", usage.get("input_tokens", usage.get("total_tokens")))
    return _int(prompt), _int(usage.get("completion_tokens", usage.get("output_tokens")))


def from_langchain(result: Any) -> tuple[int, int]:
    """(prompt, completion) tokens of a LangChain ``LLMResult``: the messages' ``usage_metadata``
    (for a stream the accumulated chunks, the usage arrives with the last one), else
    ``llm_output.token_usage``."""
    prompt = completion = 0
    for generations in getattr(result, "generations", None) or []:
        for generation in generations:
            meta = getattr(getattr(generation, "message", None), "usage_metadata", None) or {}
            prompt += _int(meta.get("input_tokens"))
            completion += _int(meta.get("output_tokens"))
    if prompt or completion:
        return prompt, completion
    return from_openai({"usage": (getattr(result, "llm_output", None) or {}).get("token_usage")})


def record(role: str, model: str | None, prompt_tokens: int = 0, completion_tokens: int = 0) -> None:
    """Queue one usage row for a completed request. Never raises."""
    try:
        who = _CURRENT.get()
        row = (who.project_id, who.user_id, model or "?", role, who.kind or role,
               _int(prompt_tokens), _int(completion_tokens))
        _QUEUE.put_nowait(row)
        _ensure_writer()
    except Exception:  # noqa: BLE001 - usage is bookkeeping; the call it describes must go on
        _warn("llm usage not queued")


def _warn(message: str) -> None:
    global _last_warning
    if time.monotonic() - _last_warning > 60:
        _last_warning = time.monotonic()
        log.warning(message, exc_info=True)


def _ensure_writer() -> None:
    global _writer
    with _WRITER_LOCK:
        if _writer is None or not _writer.is_alive():
            _writer = threading.Thread(target=_write_loop, name="llm-usage", daemon=True)
            _writer.start()


def _write_loop() -> None:
    while True:
        rows = [_QUEUE.get()]
        while len(rows) < 200:
            try:
                rows.append(_QUEUE.get_nowait())
            except queue.Empty:
                break
        try:
            _insert(rows)
        except Exception:  # noqa: BLE001 - logged and dropped
            _warn(f"{len(rows)} llm usage rows not written")
        finally:
            for _ in rows:
                _QUEUE.task_done()


def _insert(rows: list[tuple]) -> None:
    from . import db

    if not db.pool_open():
        return
    with db.connection() as conn, conn.cursor() as cur:
        cur.executemany(
            # a project or user deleted meanwhile leaves the row unattributed instead of failing the batch
            "INSERT INTO llm_usage (project_id, user_id, model, role, kind, prompt_tokens, completion_tokens)"
            " SELECT (SELECT id FROM projects WHERE id = %s::uuid),"
            " (SELECT id FROM users WHERE id = %s::uuid), %s, %s, %s, %s, %s", rows)


def flush() -> None:
    """Wait until every queued row is written (tests)."""
    _QUEUE.join()
