"""Fit a conversation into the model's context window — on a copy, never in the checkpoint.

Long chats pile up large tool results (page texts, search hits, research digests). Before every
LLM call the message list goes through :func:`compact`, which only acts once the estimated size
exceeds ``AGENT_CONTEXT_CHARS``:

1. tool results older than the last :data:`KEEP_ROUNDS` tool rounds are stubbed (head + their
   ``[Quelle n]`` lines, so old citation numbers stay usable),
2. then all tool results except those of the latest round are stubbed,
3. then whole old turns are dropped (always cut before a ``HumanMessage``, so every tool call
   keeps its tool result); the latest turn is always kept.

The checkpointed state keeps the full messages; only the prompt is shortened.
"""

from __future__ import annotations

import json
import re

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage

from ..llm import content_text

KEEP_ROUNDS = 3  # tool rounds whose results always stay verbatim (if the budget allows)
STUB_MIN_CHARS = 1500  # smaller tool results are not worth stubbing
STUB_HEAD_CHARS = 400
STUB_MAX_SOURCES = 40
_SOURCE_HEAD = re.compile(r"^\[(?:Quelle|Source) \d+\][^\n]*", re.MULTILINE)


def size(msg: BaseMessage) -> int:
    """Rough prompt size of a message in characters (content + tool call arguments)."""
    n = len(content_text(msg.content))
    for tc in getattr(msg, "tool_calls", None) or []:
        n += len(json.dumps(tc.get("args") or {}, ensure_ascii=False)) + 40
    return n + 20


def _stub(msg: ToolMessage, lang: str) -> ToolMessage:
    text = content_text(msg.content)
    heads = [h if len(h) <= 160 else h[:159] + "…" for h in _SOURCE_HEAD.findall(text)]
    note = f"[Shortened: older tool result ({len(text)} chars). Call the tool again if needed.]"
    body = text[:STUB_HEAD_CHARS].rstrip() + " …"
    if heads:
        body += "\n" + "\n".join(heads[:STUB_MAX_SOURCES])
    return ToolMessage(content=f"{note}\n{body}", tool_call_id=msg.tool_call_id, name=msg.name, id=msg.id)


def _total(messages: list) -> int:
    return sum(size(m) for m in messages)


def _stub_before(messages: list, keep_from: int, lang: str) -> list:
    return [
        _stub(m, lang)
        if i < keep_from and isinstance(m, ToolMessage) and len(content_text(m.content)) > STUB_MIN_CHARS
        else m
        for i, m in enumerate(messages)
    ]


def compact(messages: list, budget: int, lang: str = "en") -> list:
    """A (possibly) shortened copy of ``messages`` that fits ``budget`` characters if it can.

    A leading ``SystemMessage`` is always kept and counts towards the budget."""
    if budget <= 0 or _total(messages) <= budget:
        return list(messages)
    head = [messages[0]] if messages and isinstance(messages[0], SystemMessage) else []
    body = list(messages[len(head) :])
    tool_rounds = [i for i, m in enumerate(body) if isinstance(m, AIMessage) and m.tool_calls]

    # 1. stub results older than the last KEEP_ROUNDS tool rounds, 2. all but the latest round
    for keep in (KEEP_ROUNDS, 1):
        keep_from = tool_rounds[-keep] if len(tool_rounds) >= keep else 0
        body = _stub_before(body, keep_from, lang)
        if _total(head + body) <= budget:
            return head + body

    # 3. drop whole old turns (cut points: human messages), keep at least the latest turn
    cuts = [i for i, m in enumerate(body) if isinstance(m, HumanMessage) and i > 0]
    for cut in cuts:
        if _total(head + body[cut:]) <= budget:
            return head + body[cut:]
    return head + (body[cuts[-1] :] if cuts else body)
