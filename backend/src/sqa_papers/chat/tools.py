"""Chat tools: schemas, context, dispatch and the read tools over the chat's paper scope.

Every passage a tool returns is registered in the citation registry and printed as
``[Source n] <ref> · <label> · p. <page>: "<quote>"`` so the model can cite it.
"""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from ulid import ULID

from .. import llm
from . import scope as S
from . import sources

MAX_TOOL_CHARS = 14000
SECTION_CHARS = 12000
SEARCH_K = 12
ITEM_KINDS = ("figure", "table", "equation", "reference", "section")
INVALID_ARGS_KEY = "__invalid_arguments__"
_LIST_SPLIT = re.compile(r"\s*(?:\n|\||;)\s*")


@dataclass
class ToolContext:
    scope: S.Scope
    chat_id: str | None
    owner_id: str | None
    lang: str
    reg: dict
    emit: Callable[[dict], None] = lambda _ev: None
    subagent: int | None = None
    model: str | None = None
    cancel: threading.Event | None = None
    sub_count: int = 0
    project_id: str | None = None  # the chat's project (reports and project tools)
    manuscript: bool = False  # the project has a manuscript: enables the tools of chat/project_tools.py
    turn_id: str | None = None  # the running turn (suggestions remember it)

    def cancelled(self) -> bool:
        return bool(self.cancel and self.cancel.is_set())


@dataclass
class ToolResult:
    text: str
    summary: str
    events: list[dict] = field(default_factory=list)
    ok: bool = True


class ToolError(Exception):
    """A tool failure the model can read and react to."""


def _fn(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required or []},
        },
    }


_PAPER = {"type": "string", "description": "P<n>, paper ref (e.g. arxiv:2401.01234) or id"}
SCHEMAS = {
    "search": _fn(
        "search",
        "Hybrid keyword + semantic search over the papers in scope (or one paper). Returns passages.",
        {"query": {"type": "string"}, "paper": _PAPER, "k": {"type": "integer", "description": "max 30"}},
        ["query"],
    ),
    "outline": _fn(
        "outline",
        "Section outline of a paper (keys like sec:2.1, labels, pages).",
        {"paper": _PAPER},
        ["paper"],
    ),
    "list_items": _fn(
        "list_items",
        "List a paper's figures, tables, equations, references or sections with keys and captions.",
        {"paper": _PAPER, "kind": {"type": "string", "enum": list(ITEM_KINDS)}},
        ["paper", "kind"],
    ),
    "read_item": _fn(
        "read_item",
        "Read one item by key (e.g. fig:3, tab:1, eq:4, ref:12, s:412, p:37): text, caption, table cells.",
        {"paper": _PAPER, "key": {"type": "string"}},
        ["paper", "key"],
    ),
    "read_section": _fn(
        "read_section",
        "Read the full text of a section (key from outline, e.g. sec:3 or sec:2.1), paragraph by paragraph.",
        {"paper": _PAPER, "section": {"type": "string"}},
        ["paper", "section"],
    ),
    "passage": _fn(
        "passage",
        "Read the sentences around an item (key) — context for a search hit.",
        {"paper": _PAPER, "key": {"type": "string"}, "around": {"type": "integer", "description": "0-5"}},
        ["paper", "key"],
    ),
    "verify_claim": _fn(
        "verify_claim",
        "Check one statement against one paper: supported / partially / refuted / not_found with evidence.",
        {"paper": _PAPER, "claim": {"type": "string"}},
        ["paper", "claim"],
    ),
    "compare_papers": _fn(
        "compare_papers",
        "Run parallel readers, one per task (usually one per paper); returns cited digests.",
        {
            "tasks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"task": {"type": "string"}, "paper": _PAPER},
                    "required": ["task"],
                },
            }
        },
        ["tasks"],
    ),
    "ask_user": _fn(
        "ask_user",
        "Ask the user one question (optional options) or several independent ones via `questions`.",
        {
            "question": {"type": "string"},
            "options": {"type": "array", "items": {"type": "string"}},
            "questions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "question": {"type": "string"},
                        "options": {"type": "array", "items": {"type": "string"}},
                        "multi": {"type": "boolean"},
                    },
                    "required": ["question"],
                },
            },
        },
    ),
    "write_report": _fn(
        "write_report",
        "Save a Markdown report with [Source n] markers as a report document, outside the manuscript "
        "(text for the paper goes through propose_edit when the project has a manuscript).",
        {"title": {"type": "string"}, "markdown": {"type": "string"}, "report_id": {"type": "string"}},
        ["title", "markdown"],
    ),
}
MAIN_TOOLS = list(SCHEMAS)
SUB_TOOLS = ["search", "outline", "list_items", "read_item", "read_section", "passage"]


def schemas(names: list[str]) -> list[dict]:
    return [SCHEMAS[n] for n in names]


def new_id() -> str:
    return str(ULID()).lower()


# --------------------------------------------------------------------------- helpers


def as_list(value) -> list:
    """A list argument as a sloppy model sends it (list, JSON string, dict, or split string)."""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if text[:1] in "[{":
            try:
                return as_list(json.loads(text))
            except ValueError:
                pass
        return [p for p in _LIST_SPLIT.split(text) if p]
    if isinstance(value, dict):
        return [value]
    return list(value) if isinstance(value, list | tuple) else [value]


def _int(value, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


def _cap(text: str, limit: int = MAX_TOOL_CHARS) -> str:
    return text if len(text) <= limit else text[:limit] + "\n… [truncated]"


def _paper(ctx: ToolContext, args: dict) -> dict:
    try:
        return ctx.scope.resolve(args.get("paper"))
    except LookupError as exc:
        raise ToolError(str(exc)) from exc


def source_line(n: int, it: dict) -> str:
    page = f" · p. {it['page']}" if it.get("page") else ""
    label = f" · {it['label']}" if it.get("label") else ""
    return f'[Source {n}] {it.get("ref")}{label}{page}: "{sources.clip_quote(it.get("text") or "", 600)}"'


def _cite_all(ctx: ToolContext, found: list[dict], matches: list[str] | None = None) -> list[str]:
    lines = []
    for it in found:
        n = sources.register(ctx.reg, {**it, "quote": it.get("text") or ""}, matches)
        lines.append(source_line(n, it))
    return lines


def _terms(query: str) -> list[str]:
    return [t for t in re.findall(r"\w{3,}", query or "")][:8]


# --------------------------------------------------------------------------- tools


def tool_search(ctx: ToolContext, args: dict) -> ToolResult:
    query = str(args.get("query") or "").strip()
    if not query:
        raise ToolError("query is missing")
    paper = _paper(ctx, args) if args.get("paper") else None
    hits = S.search(ctx.scope, query, _int(args.get("k"), SEARCH_K, 1, 30), paper)
    if not hits:
        return ToolResult(f"No passages found for {query!r}.", "0 hits")
    lines = _cite_all(ctx, hits, _terms(query))
    return ToolResult(_cap("\n".join(lines)), f"{len(hits)} hits")


def tool_outline(ctx: ToolContext, args: dict) -> ToolResult:
    paper = _paper(ctx, args)
    secs = S.outline(paper)
    if not secs:
        return ToolResult(f"No outline for {paper['ref']} (not analysed yet?).", "no outline", ok=False)
    lines = [
        f"{s['key']}  {s['label'] or s['text'][:80]}" + (f"  (p. {s['page']})" if s["page"] else "")
        for s in secs
    ]
    return ToolResult(_cap(f"Outline of {paper['ref']}:\n" + "\n".join(lines)), f"{len(secs)} sections")


def tool_list_items(ctx: ToolContext, args: dict) -> ToolResult:
    paper = _paper(ctx, args)
    kind = str(args.get("kind") or "").strip().lower().rstrip("s")
    if kind not in ITEM_KINDS:
        raise ToolError(f"kind must be one of {', '.join(ITEM_KINDS)}")
    found = S.list_items(paper, kind)
    if not found:
        return ToolResult(f"{paper['ref']} has no {kind} items.", f"0 {kind}s")
    lines = _cite_all(ctx, found)
    return ToolResult(_cap("\n".join(lines)), f"{len(found)} {kind}s")


def tool_read_item(ctx: ToolContext, args: dict) -> ToolResult:
    paper = _paper(ctx, args)
    key = str(args.get("key") or "").strip()
    if not key:
        raise ToolError("key is missing")
    it = S.get_item(paper, key)
    n = sources.register(ctx.reg, {**it, "quote": it.get("text") or ""})
    extra = ""
    if it.get("data"):
        extra = "\nData: " + json.dumps(it["data"], ensure_ascii=False)[:6000]
    page = f" · p. {it['page']}" if it.get("page") else ""
    return ToolResult(_cap(f"[Source {n}] {it['ref']}#{it['key']}{page}\n{it.get('text') or ''}{extra}"), key)


def tool_read_section(ctx: ToolContext, args: dict) -> ToolResult:
    paper = _paper(ctx, args)
    sec = str(args.get("section") or "").strip()
    if not sec:
        raise ToolError("section is missing")
    paras = S.section_items(paper, sec)
    if not paras:
        return ToolResult(f"No text found for section {sec} of {paper['ref']}.", "empty", ok=False)
    lines, total = [], 0
    for it in paras:
        line = source_line(sources.register(ctx.reg, {**it, "quote": it.get("text") or ""}), it)
        total += len(line)
        if total > SECTION_CHARS:
            lines.append("… [section continues; use passage/search for the rest]")
            break
        lines.append(line)
    return ToolResult("\n".join(lines), f"{len(lines)} paragraphs")


def tool_passage(ctx: ToolContext, args: dict) -> ToolResult:
    paper = _paper(ctx, args)
    key = str(args.get("key") or "").strip()
    if not key:
        raise ToolError("key is missing")
    found = S.passage(paper, key, _int(args.get("around"), 2, 0, 5))
    return ToolResult(_cap("\n".join(_cite_all(ctx, found))) or "(nothing)", f"{len(found)} sentences")


def tool_verify_claim(ctx: ToolContext, args: dict) -> ToolResult:
    paper = _paper(ctx, args)
    claim = str(args.get("claim") or "").strip()
    if not claim:
        raise ToolError("claim is missing")
    res = S.verify_claim(paper, claim)
    label = res.get("label") or res.get("verdict") or "unknown"
    lines = [f"Verdict: {label}", f"Rationale: {res.get('rationale') or ''}"]
    for ev in res.get("evidence") or []:
        it = S.norm_item(ev, paper)
        lines.append(source_line(sources.register(ctx.reg, {**it, "quote": it.get("text") or ""}), it))
    return ToolResult("\n".join(lines), str(label))


def tool_write_report(ctx: ToolContext, args: dict) -> ToolResult:
    from . import store

    title = str(args.get("title") or "").strip() or "Report"
    md = str(args.get("markdown") or "").strip()
    if not md:
        raise ToolError("markdown is missing")
    from .citations import cited_numbers, strip_unknown

    md = strip_unknown(md, sources.numbers(ctx.reg))
    cited = sources.subset(ctx.reg, cited_numbers(md))
    rid = store.save_report_from_chat(
        owner_id=ctx.owner_id,
        chat_id=ctx.chat_id,
        project_id=ctx.project_id,
        report_id=str(args.get("report_id") or "") or None,
        title=title,
        markdown=md,
        sources=cited,
    )
    ev = {"type": "report", "id": rid, "title": title}
    return ToolResult(f"Report saved (id {rid}, {len(cited)} sources cited).", title, [ev])


def tool_compare_papers(ctx: ToolContext, args: dict) -> ToolResult:
    from .subagents import run_compare

    return run_compare(ctx, args)


_DISPATCH: dict[str, Callable[[ToolContext, dict], ToolResult]] = {
    "search": tool_search,
    "outline": tool_outline,
    "list_items": tool_list_items,
    "read_item": tool_read_item,
    "read_section": tool_read_section,
    "passage": tool_passage,
    "verify_claim": tool_verify_claim,
    "write_report": tool_write_report,
    "compare_papers": tool_compare_papers,
}


def _query_of(tc: dict) -> str:
    """The text a tool call will embed as a search query ('' when it embeds nothing)."""
    args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
    if tc.get("name") == "search" and args.get("paper"):  # cross-paper search is keyword only
        return str(args.get("query") or "").strip()
    if tc.get("name") == "verify_claim":
        return str(args.get("claim") or "").strip()
    return ""


def prefetch_queries(calls: list[dict]) -> None:
    """Embed the search queries of one model round in a single request before its tools run.

    Each paper search embeds its query; run one by one, a round with three searches would ask the
    server for embedding, rerank, embedding, rerank, … With the vectors cached up front the round
    is one embedding request followed by the reranks (docs/develop/llm-calls.md)."""
    texts = [q for q in (_query_of(tc) for tc in calls) if q]
    if len(set(texts)) > 1:
        llm.embed_queries(texts)


def dispatch(ctx: ToolContext, name: str, args: dict | None, allowed: list[str] | None = None) -> ToolResult:
    """Run one tool; errors become a failed ToolResult the model can read and react to."""
    fn = _DISPATCH.get(name) if name in (allowed if allowed is not None else MAIN_TOOLS) else None
    if fn is None:
        return ToolResult(f"Unknown or unavailable tool: {name}", f"unknown tool {name}", ok=False)
    try:
        return fn(ctx, dict(args or {}))
    except (ToolError, LookupError) as exc:
        return ToolResult(f"Error: {exc}", str(exc)[:160], ok=False)
    except Exception as exc:  # noqa: BLE001 - a failing tool must not kill the turn
        msg = f"{type(exc).__name__}: {exc}"
        return ToolResult(f"Error: {msg}", msg[:160], ok=False)


def short_args(args: dict, limit: int = 300) -> dict:
    return {
        k: (v[:limit] + "…" if isinstance(v, str) and len(v) > limit else v) for k, v in (args or {}).items()
    }


# --------------------------------------------------------------------------- ask_user / tool calls

ASK_MAX_QUESTIONS = 8
ASK_MAX_OPTIONS = 8


def ask_spec(args: dict) -> dict:
    """``{question, options, questions: [{id, question, options, multi}]}`` of an ``ask_user`` call."""

    def clean(opts) -> list[str]:
        return [str(o).strip() for o in as_list(opts) if str(o).strip()][:ASK_MAX_OPTIONS]

    items, seen = [], set()
    for i, raw in enumerate(as_list(args.get("questions"))[:ASK_MAX_QUESTIONS], 1):
        raw = {"question": raw} if isinstance(raw, str) else raw
        text = str((raw or {}).get("question") or "").strip() if isinstance(raw, dict) else ""
        if not text:
            continue
        qid = re.sub(r"\s+", "_", str(raw.get("id") or "").strip())[:40] or f"q{i}"
        while qid in seen:
            qid += "_"
        seen.add(qid)
        items.append(
            {
                "id": qid,
                "question": text,
                "options": clean(raw.get("options")),
                "multi": bool(raw.get("multi")),
            }
        )
    question = str(args.get("question") or "").strip()
    if len(items) > 1 or (items and items[0]["multi"]):
        return {"question": question or "Please answer these questions:", "options": [], "questions": items}
    if items:
        return {
            "question": items[0]["question"],
            "options": items[0]["options"],
            "questions": [{**items[0], "id": "q1"}],
        }
    options = clean(args.get("options"))
    q = question or "?"
    return {
        "question": q,
        "options": options,
        "questions": [{"id": "q1", "question": q, "options": options, "multi": False}],
    }


def round_tool_calls(acc, seen_ids: set[str]) -> list[dict]:
    """Tool calls of a round made safe: invalid JSON args kept as an error marker, ids unique."""
    calls = [dict(tc) for tc in getattr(acc, "tool_calls", None) or []]
    for bad in getattr(acc, "invalid_tool_calls", None) or []:
        calls.append(
            {
                "name": bad.get("name") or "",
                "args": {INVALID_ARGS_KEY: str(bad.get("args") or "")[:2000]},
                "id": bad.get("id"),
                "type": "tool_call",
            }
        )
    for tc in calls:
        if not isinstance(tc.get("args"), dict):
            tc["args"] = {INVALID_ARGS_KEY: str(tc.get("args"))[:2000]}
        if not tc.get("id") or tc["id"] in seen_ids:
            tc["id"] = "call_" + new_id()
        seen_ids.add(tc["id"])
    return calls
