"""``compare_papers``: parallel reader subagents (usually one per paper) with merged citations."""

from __future__ import annotations

import contextvars
import os
from concurrent.futures import ThreadPoolExecutor

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from ..llm import content_text, make_llm, strip_think
from . import citations, prompts, sources
from .compact import compact
from .tools import (
    INVALID_ARGS_KEY,
    SUB_TOOLS,
    ToolContext,
    ToolResult,
    as_list,
    dispatch,
    prefetch_queries,
    round_tool_calls,
    schemas,
    short_args,
    source_line,
)

SUB_MAX_ROUNDS = 8
SUMMARY_CHARS = 200


def max_subagents() -> int:
    return max(1, int(os.environ.get("AGENT_MAX_SUBAGENTS", "4")))


def context_chars() -> int:
    return int(os.environ.get("AGENT_CONTEXT_CHARS", "120000"))


def _complete(llm, messages: list, ctx: ToolContext):
    acc = None
    for chunk in llm.stream(compact(messages, context_chars())):
        if ctx.cancelled():
            return None
        acc = chunk if acc is None else acc + chunk
    return acc


def _run_tools(ctx: ToolContext, index: int, calls: list[dict], messages: list) -> None:
    prefetch_queries(calls)
    for tc in calls:
        name, args, cid = tc.get("name") or "", tc.get("args") or {}, tc.get("id") or ""
        eid = f"s{index}-{cid}"
        if ctx.cancelled():
            res = ToolResult(prompts.ABORTED_TOOL, "stopped", ok=False)
        elif INVALID_ARGS_KEY in args:
            msg = prompts.INVALID_ARGS.format(name=name, args=args[INVALID_ARGS_KEY][:300])
            res = ToolResult(msg, msg[:160], ok=False)
        else:
            ctx.emit(
                {
                    "type": "tool",
                    "id": eid,
                    "name": name,
                    "args": short_args(args),
                    "status": "active",
                    "subagent": index,
                }
            )
            res = dispatch(ctx, name, args, allowed=SUB_TOOLS)
            ctx.emit(
                {
                    "type": "tool",
                    "id": eid,
                    "name": name,
                    "status": "done" if res.ok else "error",
                    "summary": res.summary,
                    "subagent": index,
                }
            )
        messages.append(ToolMessage(content=res.text, tool_call_id=cid, name=name))


def run_subagent(parent: ToolContext, index: int, task: str, paper: dict | None) -> dict:
    """One reader loop. Returns ``{index, task, text, reg, ok}`` (``reg`` = local registry)."""
    emit = parent.emit
    emit({"type": "subagent", "index": index, "task": task, "status": "active"})
    ctx = ToolContext(
        scope=parent.scope,
        chat_id=parent.chat_id,
        owner_id=parent.owner_id,
        lang=parent.lang,
        reg=sources.new(),
        emit=emit,
        subagent=index,
        cancel=parent.cancel,
    )
    try:
        model = os.environ.get("LLM_SUBAGENT_MODEL") or parent.model
        llm = make_llm(model, tools=schemas(SUB_TOOLS))
        messages: list = [
            SystemMessage(content=prompts.subagent_system_prompt()),
            HumanMessage(content=prompts.subagent_task_message(task, paper)),
        ]
        final, seen = None, set()
        for _ in range(SUB_MAX_ROUNDS):
            ai = None if ctx.cancelled() else _complete(llm, messages, ctx)
            if ai is None:
                break
            calls = round_tool_calls(ai, seen)
            text = strip_think(content_text(ai.content))
            messages.append(AIMessage(content="" if calls else text, tool_calls=calls))
            if not calls:
                final = text
                break
            _run_tools(ctx, index, calls, messages)
        if final is None and not ctx.cancelled():
            ai = _complete(make_llm(model), messages + [HumanMessage(content=prompts.FINAL_ROUND)], ctx)
            final = strip_think(content_text(ai.content)) if ai is not None else ""
        final = (final or "").strip()
        emit({"type": "subagent", "index": index, "status": "done", "summary": final[:SUMMARY_CHARS]})
        return {"index": index, "task": task, "text": final, "reg": ctx.reg, "ok": True}
    except Exception as exc:  # noqa: BLE001 - one failing reader must not sink the others
        detail = f"{type(exc).__name__}: {exc}"
        emit({"type": "subagent", "index": index, "status": "error", "summary": detail[:SUMMARY_CHARS]})
        return {"index": index, "task": task, "text": "", "reg": ctx.reg, "ok": False, "error": detail}


def merge_results(reg: dict, results: list[dict]) -> str:
    """Fold each reader's registry into ``reg`` and renumber its digest's citations."""
    blocks = []
    for r in results:
        mapping = sources.merge_into(reg, r["reg"])
        head = f"## Task {r['index']}: {r['task']}"
        if not r.get("ok"):
            blocks.append(f"{head}\nFailed: {r.get('error') or ''}")
            continue
        text = citations.renumber(r["text"], mapping) or "(no answer)"
        cited = [n for n in citations.cited_numbers(text) if sources.get(reg, n)]
        lines = [
            source_line(n, {**sources.get(reg, n), "text": sources.get(reg, n)["quote"]}) for n in cited[:12]
        ]
        if lines:
            text += "\n\nCited passages:\n" + "\n".join(lines)
        blocks.append(f"{head}\n{text}")
    return "\n\n".join(blocks)


def _tasks(ctx: ToolContext, args: dict) -> list[tuple[str, dict | None]]:
    out = []
    for raw in as_list(args.get("tasks")):
        raw = {"task": raw} if isinstance(raw, str) else raw
        if not isinstance(raw, dict) or not str(raw.get("task") or "").strip():
            continue
        paper = None
        if raw.get("paper"):
            try:
                paper = ctx.scope.resolve(raw["paper"])
            except LookupError:
                paper = None
        out.append((str(raw["task"]).strip(), paper))
    return out


def run_compare(ctx: ToolContext, args: dict) -> ToolResult:
    tasks = _tasks(ctx, args)
    if not tasks:
        return ToolResult("Error: tasks is missing or empty", "no tasks", ok=False)
    limit = max_subagents()
    dropped, tasks = tasks[limit:], tasks[:limit]
    base = ctx.sub_count
    ctx.sub_count += len(tasks)
    with ThreadPoolExecutor(max_workers=len(tasks), thread_name_prefix="reader") as pool:
        # the LangGraph stream writer lives in contextvars, which pool threads do not inherit
        futures = [
            pool.submit(contextvars.copy_context().run, run_subagent, ctx, base + i, task, paper)
            for i, (task, paper) in enumerate(tasks, 1)
        ]
        results = [f.result() for f in futures]
    text = merge_results(ctx.reg, results)
    if dropped:
        text += f"\n\nNote: only {limit} tasks per call; not run: " + "; ".join(t for t, _ in dropped)
    ok = sum(1 for r in results if r.get("ok"))
    return ToolResult(text, f"{ok}/{len(results)} readers done", ok=ok > 0)
