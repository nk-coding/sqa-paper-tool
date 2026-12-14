"""LangGraph agent: ``START → agent ⇄ tools → END``.

No LangGraph checkpointer: the full message history lives in ``chat_messages`` and is passed in by
the engine at the start of every turn (no extra dependency, one source of truth in Postgres).

* ``agent``: one streamed LLM round with all tools bound (``text`` / ``reasoning`` deltas,
  ``discard`` when the round turns into tool calls). After ``AGENT_MAX_STEPS`` rounds one final
  round runs without tools. The system prompt is rebuilt every round from the scope (never stored).
* ``tools``: runs the round's tool calls sequentially; the only writer of the citation registry.
  ``ask_user`` pauses the turn (``pending``); the next turn answers it.

No ``from __future__ import annotations``: LangGraph reads the State annotations at runtime.
"""

import json
import logging
import os
import threading
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from ..llm import ThinkSplitter, content_text, finish_reason, make_llm, reasoning_text
from . import citations, prompts, sources
from .compact import compact
from .project_tools import tool_names
from .scope import Scope
from .tools import (
    INVALID_ARGS_KEY,
    ToolContext,
    ask_spec,
    dispatch,
    prefetch_queries,
    round_tool_calls,
    schemas,
    short_args,
)

log = logging.getLogger(__name__)


def max_steps() -> int:
    return int(os.environ.get("AGENT_MAX_STEPS", "30"))


def context_chars() -> int:
    return int(os.environ.get("AGENT_CONTEXT_CHARS", "120000"))


class State(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    sources: dict
    scope: Any  # Scope (not serialised: no checkpointer)
    chat_id: str
    owner_id: str
    project_id: str | None
    manuscript: bool
    turn_id: str | None
    lang: str
    model: str | None
    thinking: bool | None
    round: int
    sub_count: int
    pending: dict | None


_CANCEL: dict[str, threading.Event] = {}
_CANCEL_LOCK = threading.Lock()


def cancel_event(chat_id: str) -> threading.Event:
    with _CANCEL_LOCK:
        ev = _CANCEL.get(chat_id)
        if ev is None:
            ev = _CANCEL[chat_id] = threading.Event()
        return ev


def forget(chat_id: str) -> None:
    with _CANCEL_LOCK:
        _CANCEL.pop(chat_id, None)


def _writer():
    try:
        from langgraph.config import get_stream_writer

        return get_stream_writer()
    except Exception:  # noqa: BLE001 - not inside a streaming run
        return lambda _ev: None


def system_prompt(state: dict) -> str:
    from .subagents import max_subagents

    scope: Scope = state["scope"]
    text = prompts.main_system_prompt(
        lang=state.get("lang") or "en",
        papers=scope.papers,
        scope_name=scope.name,
        max_subagents=max_subagents(),
    )
    if state.get("manuscript"):
        text += prompts.project_section(_project_title(state["project_id"]))
    if state.get("project_id"):
        text += prompts.sources_section()
    return text


def _project_title(project_id: str) -> str:
    from .. import db

    with db.connection() as conn:
        row = conn.execute("SELECT title FROM projects WHERE id = %s", (str(project_id),)).fetchone()
    return row["title"] if row else ""


def _stream_round(llm, messages: list, emit, cancel: threading.Event) -> tuple[Any, str, bool, bool]:
    """Stream one model call → (accumulated chunk, answer text, text emitted, cancelled)."""
    acc, text_open, think = None, False, ThinkSplitter()

    def relay(pieces: list[tuple[str, str]]) -> None:
        nonlocal text_open
        for kind, piece in pieces:
            if kind == "text":
                text_open = True
                emit({"type": "text", "delta": piece})
            elif kind == "reasoning":
                emit({"type": "reasoning", "delta": piece})
            else:  # "retract": streamed answer text turned out to be thinking
                if text_open:
                    emit({"type": "discard"})
                    text_open = False
                if piece:
                    emit({"type": "reasoning", "delta": piece})

    for chunk in llm.stream(messages):
        if cancel.is_set():
            relay(think.flush())
            return acc, think.answer, text_open, True
        acc = chunk if acc is None else acc + chunk
        rc = reasoning_text(chunk)
        if rc:
            emit({"type": "reasoning", "delta": rc})
        relay(think.feed(content_text(chunk.content)))
    relay(think.flush())
    return acc, think.answer, text_open, cancel.is_set()


def _call_ids(messages: list) -> set[str]:
    ids: set[str] = set()
    for m in messages:
        if isinstance(m, AIMessage):
            ids.update(tc.get("id") for tc in m.tool_calls or [] if tc.get("id"))
        elif isinstance(m, ToolMessage) and m.tool_call_id:
            ids.add(m.tool_call_id)
    return ids


def agent_node(state: State) -> dict:
    emit = _writer()
    cancel = cancel_event(state.get("chat_id") or "")
    final = int(state.get("round") or 0) >= max_steps()
    history = list(state.get("messages") or [])
    base = compact([SystemMessage(content=system_prompt(state))] + history, context_chars())

    default_thinking = state.get("thinking")

    def call(with_tools: bool, thinking=default_thinking):
        msgs = base if with_tools else base + [HumanMessage(content=prompts.FINAL_ROUND)]
        llm = make_llm(
            state.get("model"),
            tools=schemas(tool_names(bool(state.get("manuscript")))) if with_tools else None,
            thinking=thinking is not False,
        )
        return _stream_round(llm, msgs, emit, cancel)

    def calls_of(acc, cancelled: bool) -> list:
        return [] if cancelled or final else round_tool_calls(acc, _call_ids(history))

    acc, content, text_open, cancelled = call(not final)
    tool_calls = calls_of(acc, cancelled)
    if not cancelled and not tool_calls and (finish_reason(acc) == "length" or not content.strip()):
        log.warning("empty or cut agent round - retrying without thinking")
        if text_open:
            emit({"type": "discard"})
        acc, content, text_open, cancelled = call(not final, False)
        tool_calls = calls_of(acc, cancelled)
        if not cancelled and not tool_calls and not content.strip():
            emit({"type": "text", "delta": prompts.EMPTY_ROUND})
            emit({"type": "error", "detail": prompts.EMPTY_ROUND})
            content, text_open = prompts.EMPTY_ROUND, True
    if tool_calls and text_open:
        emit({"type": "discard"})
    if not tool_calls:  # hallucinated citation numbers must not live on in the history
        content = citations.strip_unknown(content, sources.numbers(state.get("sources")))
    msg = AIMessage(content="" if tool_calls else content, tool_calls=tool_calls)
    return {"messages": [msg], "round": int(state.get("round") or 0) + 1}


def _one_call(ctx: ToolContext, tc: dict, pending: dict | None) -> tuple[ToolMessage | None, dict | None]:
    name, args, cid = tc.get("name") or "", tc.get("args") or {}, tc.get("id") or ""
    emit = ctx.emit
    if ctx.cancelled():
        return ToolMessage(content=prompts.ABORTED_TOOL, tool_call_id=cid, name=name), pending
    if INVALID_ARGS_KEY in args:
        text = prompts.INVALID_ARGS.format(name=name, args=args[INVALID_ARGS_KEY][:300])
        emit({"type": "tool", "id": cid, "name": name, "args": {}, "status": "error", "summary": text[:160]})
        return ToolMessage(content=text, tool_call_id=cid, name=name), pending
    if name == "ask_user":
        if pending is not None:
            return ToolMessage(content=prompts.ONE_ASK, tool_call_id=cid, name=name), pending
        pending = {"id": cid, **ask_spec(args)}
        emit({"type": "ask_user", **pending})
        return None, pending  # the next turn adds the ToolMessage with the answer
    emit({"type": "tool", "id": cid, "name": name, "args": short_args(args), "status": "active"})
    before = json.dumps(ctx.reg, sort_keys=True, default=str)
    res = dispatch(ctx, name, args, tool_names(ctx.manuscript))
    emit(
        {
            "type": "tool",
            "id": cid,
            "name": name,
            "status": "done" if res.ok else "error",
            "summary": res.summary,
        }
    )
    for ev in res.events:
        emit(ev)
    if json.dumps(ctx.reg, sort_keys=True, default=str) != before:
        emit({"type": "sources", "sources": sources.items(ctx.reg)})
    return ToolMessage(content=res.text, tool_call_id=cid, name=name), pending


def tools_node(state: State) -> dict:
    ctx = ToolContext(
        scope=state["scope"],
        chat_id=state.get("chat_id"),
        owner_id=state.get("owner_id"),
        lang=prompts.norm_lang(state.get("lang")),
        reg=sources.copy(state.get("sources")),
        emit=_writer(),
        model=state.get("model"),
        cancel=cancel_event(state.get("chat_id") or ""),
        sub_count=int(state.get("sub_count") or 0),
        project_id=state.get("project_id"),
        manuscript=bool(state.get("manuscript")),
        turn_id=state.get("turn_id"),
    )
    out, pending = [], None
    calls = list(getattr(state["messages"][-1], "tool_calls", None) or [])
    prefetch_queries(calls)
    for tc in calls:
        msg, pending = _one_call(ctx, tc, pending)
        if msg is not None:
            out.append(msg)
    return {"messages": out, "sources": ctx.reg, "pending": pending, "sub_count": ctx.sub_count}


def _after_agent(state: State) -> str:
    if cancel_event(state.get("chat_id") or "").is_set():
        return END
    last = (state.get("messages") or [None])[-1]
    return "tools" if getattr(last, "tool_calls", None) else END


def _after_tools(state: State) -> str:
    return END if state.get("pending") or cancel_event(state.get("chat_id") or "").is_set() else "agent"


_GRAPH = None
_LOCK = threading.Lock()


def get_graph():
    global _GRAPH
    with _LOCK:
        if _GRAPH is None:
            g = StateGraph(State)
            g.add_node("agent", agent_node)
            g.add_node("tools", tools_node)
            g.add_edge(START, "agent")
            g.add_conditional_edges("agent", _after_agent, {"tools": "tools", END: END})
            g.add_conditional_edges("tools", _after_tools, {"agent": "agent", END: END})
            _GRAPH = g.compile()
    return _GRAPH


def run_config() -> dict:
    return {"recursion_limit": 4 * max_steps() + 20}
