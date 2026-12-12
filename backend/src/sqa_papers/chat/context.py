"""The context a user attaches to a chat turn (the chat dock beside the editor or the reader): the open
manuscript file with its selected lines, or the open paper with its selected item.

It reaches the agent as a short note in front of the user's message (stored with the turn's
messages, so later turns still see what was meant by "this"). It never widens the scope: a paper
outside the chat's scope is left out of the note.
"""

from __future__ import annotations

from .scope import Scope

MAX_SELECTION_CHARS = 8000


def _file_lines(ctx: dict) -> list[str]:
    path = str(ctx.get("file") or "").strip()
    sel = ctx.get("selection") or None
    if not path:
        return []
    if not sel:
        return [f"- Open manuscript file: {path}"]
    start, end = int(sel["start_line"]), int(sel["end_line"])
    span = f"line {start}" if start == end else f"lines {start}-{end}"
    text = str(sel.get("text") or "")
    if len(text) > MAX_SELECTION_CHARS:
        text = text[:MAX_SELECTION_CHARS] + "\n[… selection shortened]"
    if not text.strip():
        return [f"- Open manuscript file: {path}, cursor at {span}"]
    return [f"- Selected in the manuscript file {path}, {span}:", '"""', text, '"""']


def _paper_lines(ctx: dict, scope: Scope) -> list[str]:
    paper_id = ctx.get("paper_id")
    if not paper_id:
        return []
    try:
        paper = scope.resolve(str(paper_id))
    except LookupError:
        return []
    n = next(i for i, p in enumerate(scope.papers, 1) if p is paper)
    title = paper.get("title") or "(untitled)"
    lines = [f"- Open paper: P{n} {paper.get('ref')} — {title}"]
    key = str(ctx.get("item_key") or "").strip()
    if key:
        lines.append(f"- Selected item of that paper: {key} (address {paper.get('ref')}#{key})")
    return lines


def context_note(ctx: dict | None, scope: Scope) -> str:
    """The note to put in front of the message, or "" when nothing usable is attached."""
    if not ctx:
        return ""
    lines = _file_lines(ctx) + _paper_lines(ctx, scope)
    if not lines:
        return ""
    head = 'Context the user attached to this message (what "this" refers to):'
    return "\n".join([head, *lines, "", "Message:", ""])
