"""Run one chat turn and yield its SSE events.

Event types (``{"type": …}``): ``session {chat_id, turn_id}``, ``text {delta}``, ``reasoning {delta}``,
``discard``, ``tool {id, name, args?, status, summary?, subagent?}``, ``subagent {index, task?, status,
summary?}``, ``sources {sources}``, ``ask_user {id, question, options, questions}``, ``report {id,
title}``, ``verify {status, count? | claims?}``, ``answer_patch {text}``, ``done {turn_id, status,
answer}``, ``error {detail}``; project chats also ``suggestion {id, path, status, turn_id}`` when the agent
proposed an edit (live only, not stored in the turn's steps). The stream ends with ``data: [DONE]``.

The turn runs in a worker thread feeding a queue, so the answer is persisted even when the client
disconnects (which sets the chat's cancel flag, like ``POST /chats/{id}/cancel``).
"""

from __future__ import annotations

import logging
import os
import queue
import threading
from collections.abc import Iterator

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from .. import llm_priority, llm_trace, llm_usage
from . import graph as G
from . import sources, store, verify
from .context import context_note
from .project_tools import has_manuscript
from .scope import load_scope

log = logging.getLogger(__name__)

TITLE_CHARS = 60
_RUNNING: dict[str, object] = {}
_RUNNING_LOCK = threading.Lock()
_END = object()


def verify_enabled() -> bool:
    return os.environ.get("CHAT_VERIFY", "1").lower() not in ("0", "false", "no", "off")


def stop(chat_id: str) -> bool:
    with _RUNNING_LOCK:
        running = chat_id in _RUNNING
    if running:
        G.cancel_event(chat_id).set()
    return running


def is_running(chat_id: str) -> bool:
    with _RUNNING_LOCK:
        return chat_id in _RUNNING


def make_title(message: str, limit: int = TITLE_CHARS) -> str:
    text = " ".join((message or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    return (cut[:space] if space > limit // 2 else cut).rstrip(" ,.;:") + "…"


class Timeline:
    """Folds the event stream into what a turn row stores: answer, reasoning, steps."""

    def __init__(self) -> None:
        self.answer, self.reasoning, self.steps = "", "", []
        self._tools: dict[str, dict] = {}

    def feed(self, ev: dict) -> None:
        t = ev.get("type")
        if t == "text":
            self.answer += ev.get("delta") or ""
        elif t == "discard":
            self.answer = ""
        elif t == "reasoning":
            self.reasoning += ev.get("delta") or ""
        elif t == "tool":
            step = self._tools.get(ev["id"])
            if step is None:
                step = self._tools[ev["id"]] = {
                    "kind": "tool",
                    **{k: v for k, v in ev.items() if k != "type"},
                }
                self.steps.append(step)
            else:
                step.update({k: v for k, v in ev.items() if k != "type"})
        elif t in ("subagent", "ask_user", "report"):
            self.steps.append({"kind": t, **{k: v for k, v in ev.items() if k != "type"}})
        elif t == "answer_patch":
            self.answer = ev.get("text") or self.answer


def _open_calls(messages: list) -> list[dict]:
    """Tool calls of the last AI message that have no ToolMessage yet (stopped / pending turn)."""
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    last_ai = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
    return [tc for tc in (getattr(last_ai, "tool_calls", None) or []) if tc.get("id") not in answered]


def _answer_text(pending: dict | None, answers: dict | None, message: str) -> str:
    if not pending or not answers:
        return message
    lines = [
        f"{q['question']} → {answers.get(q['id']) or '(skipped)'}" for q in pending.get("questions") or []
    ]
    return "\n".join(lines) or message


def _prepare(chat: dict, message: str, answers: dict | None, note: str = "") -> tuple[list, list]:
    """(history, new input messages) — closes open tool calls (ask_user answer or 'stopped'); ``note``
    (the attached context, :mod:`.context`) goes in front of the new human message."""
    history = store.load_messages(str(chat["id"]))
    new: list = []
    pending = chat.get("pending")
    for tc in _open_calls(history):
        if pending and tc.get("id") == pending.get("id"):
            new.append(
                ToolMessage(
                    content=_answer_text(pending, answers, message), tool_call_id=tc["id"], name="ask_user"
                )
            )
        else:
            new.append(
                ToolMessage(
                    content="(not run: the turn was stopped)",
                    tool_call_id=tc["id"],
                    name=tc.get("name") or "",
                )
            )
    if not (pending and answers):
        new.append(HumanMessage(content=note + message))
    return history, new


def run_turn_events(
    chat: dict,
    message: str,
    *,
    lang: str | None = None,
    model: str | None = None,
    thinking: bool | None = None,
    answers: dict | None = None,
    context: dict | None = None,
) -> Iterator[dict]:
    chat_id, token = str(chat["id"]), object()
    with _RUNNING_LOCK:
        busy = chat_id in _RUNNING
        if not busy:
            _RUNNING[chat_id] = token
    if busy:
        yield {"type": "error", "detail": "A turn is already running for this chat."}
        return
    q: queue.Queue = queue.Queue()
    try:
        G.cancel_event(chat_id).clear()
        args = (q, token, chat, message, lang, model, thinking, answers, context)
        threading.Thread(target=_work, args=args, name=f"turn-{chat_id}", daemon=True).start()
    except BaseException:
        _release(chat_id, token)
        raise
    finished = False
    try:
        while True:
            ev = q.get()
            if ev is _END:
                finished = True
                return
            yield ev
    finally:
        with _RUNNING_LOCK:
            mine = _RUNNING.get(chat_id) is token
        if not finished and mine:
            G.cancel_event(chat_id).set()


def _release(chat_id: str, token: object) -> None:
    with _RUNNING_LOCK:
        if _RUNNING.get(chat_id) is token:
            del _RUNNING[chat_id]


def _work(q, token, chat, message, lang, model, thinking, answers, context=None) -> None:
    chat_id = str(chat["id"])
    try:
        # background model calls hold back meanwhile; the tally counts the turn's model switches
        with (llm_priority.interactive_turn(), llm_trace.tally() as used,
              llm_usage.attribute(chat["project_id"], chat["owner_id"], "chat")):
            _turn(q.put, chat, message, lang, model, thinking, answers, context)
        log.info("chat turn of %s: %s", chat_id, used.summary())
    except Exception as exc:  # noqa: BLE001
        log.exception("chat turn failed")
        q.put({"type": "error", "detail": f"{type(exc).__name__}: {exc}"})
    finally:
        _release(chat_id, token)
        q.put(_END)


def _scope_of(chat: dict):
    """Papers in scope: the project's papers (narrowed to the chat's ``paper_ids`` if it has any)."""
    return load_scope(str(chat["project_id"]), [str(p) for p in chat.get("paper_ids") or []])


def _turn(put, chat, message, lang, model, thinking, answers, context=None) -> None:
    chat_id = str(chat["id"])
    turn_id = store.start_turn(chat_id, message)
    put({"type": "session", "chat_id": chat_id, "turn_id": turn_id})
    if not chat.get("title"):
        store.update_chat(chat_id, title=make_title(message))
    scope = _scope_of(chat)
    history, new_input = _prepare(chat, message, answers, context_note(context, scope))
    reg = sources.restore(store.load_sources(chat_id))
    state = {
        "messages": history + new_input,
        "sources": reg,
        "chat_id": chat_id,
        "owner_id": str(chat["owner_id"]),
        "project_id": str(chat["project_id"]),
        "manuscript": has_manuscript(str(chat["project_id"])),
        "turn_id": turn_id,
        "scope": scope,
        "lang": lang or chat.get("lang") or "en",
        "model": model or chat.get("model"),
        "thinking": thinking,
        "round": 0,
        "sub_count": 0,
        "pending": None,
    }
    tl, final, error = Timeline(), state, None

    def emit(ev: dict) -> None:
        tl.feed(ev)
        put(ev)

    try:
        for mode, data in G.get_graph().stream(state, G.run_config(), stream_mode=["custom", "values"]):
            if mode == "custom":
                emit(data)
            else:
                final = data
    except Exception as exc:  # noqa: BLE001 - persist what we have
        log.exception("agent graph failed")
        error = f"{type(exc).__name__}: {exc}"
        emit({"type": "error", "detail": error})
    _finish(emit, chat_id, turn_id, len(history), final, tl, error)


def _finish(
    emit, chat_id: str, turn_id: str, n_history: int, final: dict, tl: Timeline, error: str | None
) -> None:
    cancelled = G.cancel_event(chat_id).is_set()
    messages = list(final.get("messages") or [])[n_history:]
    reg = final.get("sources") or sources.new()
    pending = final.get("pending")
    claims = None
    last = messages[-1] if messages else None
    if (
        verify_enabled()
        and not (cancelled or pending or error)
        and isinstance(last, AIMessage)
        and not last.tool_calls
    ):
        try:
            mended, claims = verify.verify_answer(tl.answer, reg, emit)
            if mended != tl.answer:
                messages[-1] = AIMessage(content=mended)
        except Exception:  # noqa: BLE001 - verification is best effort
            log.warning("verification failed", exc_info=True)
    store.append_messages(chat_id, turn_id, messages)
    store.save_sources(chat_id, sources.items(reg))
    store.update_chat(chat_id, pending=pending)
    status = "error" if error else "cancelled" if cancelled else "waiting" if pending else "done"
    store.finish_turn(
        turn_id,
        answer=tl.answer,
        reasoning=tl.reasoning,
        steps=tl.steps,
        verification=claims,
        status=status,
        error=error,
    )
    emit({"type": "done", "turn_id": turn_id, "status": status, "answer": tl.answer})
