"""Project chat tools over the project's sources (ADR 2, decision 2026-12-14: the chat reads and cites
sources like papers).

The chat is internal (behind the llm-proxy), so it reads every source of its project, confidential ones
included, uncapped — like confidential papers. Every span a tool returns is registered in the citation
registry under its address (``src:<key>@<version>#<selector>``) and printed as ``[Source n]``, so the
answer cites it and ``attach_evidence`` / ``propose_edit`` can link it to a claim.
"""

from __future__ import annotations

import re

from .. import db
from ..access.common import AccessError
from ..sources import address, model, resolve, service
from ..writing import project as P
from . import sources
from .tools import _DISPATCH, SCHEMAS, ToolContext, ToolError, ToolResult, _cap, _fn

MAX_SEARCH_HITS = 20
_SOURCE = {"type": "string", "description": "the source's key (from list_sources), e.g. eval-py"}

SCHEMAS.update({
    "list_sources": _fn("list_sources",
                        "List the project's sources (code, notes, images): key, kind, name, version.", {}),
    "read_source": _fn(
        "read_source",
        "Read a source (whole, or `selector`: lines L10-L42; notes also paragraphs p:2; images rect:x0,y0,"
        "x1,y1, read as what a vision model said about it) with line numbers. "
        "The span is labelled [Source n]; cite it, and link it to a claim with its address.",
        {"source": _SOURCE, "selector": {"type": "string"}}, ["source"]),
    "search_sources": _fn(
        "search_sources",
        "Find lines (code, notes) and sentences (web links) of the project's sources that contain all "
        "words of `query` (case-insensitive).",
        {"query": {"type": "string"}}, ["query"]),
})
SOURCE_TOOLS = ["list_sources", "read_source", "search_sources"]


def _run(ctx: ToolContext, fn):
    """``fn(conn, who)`` as the chat's owner (any member role reads sources)."""
    if not ctx.project_id:
        raise ToolError("this chat is not attached to a project")
    try:
        with db.connection() as conn:
            role = P.require_member(conn, ctx.project_id, ctx.owner_id, "viewer")
            who = P.Who(project_id=str(ctx.project_id), role=role, user_id=ctx.owner_id, origin="agent")
            return fn(conn, who)
    except AccessError as exc:
        raise ToolError(exc.detail) from exc


def register_span(ctx: ToolContext, out: dict) -> int:
    """Register a read (``service.read`` shape) in the citation registry; its ``[Source n]`` number."""
    src = out["source"]
    ref = f"src:{src['key']}@{out['version']}"
    return sources.register(ctx.reg, {
        "ref": ref, "key": out["selector"] or out["label"], "kind": src["kind"], "title": src["name"],
        "label": f"{src.get('path') or src['name']} {out['label']}", "quote": out["text"] or "",
        "locator": out["locator"], "paper_id": None, "page": None})


def tool_list_sources(ctx: ToolContext, args: dict) -> ToolResult:
    rows = _run(ctx, lambda conn, who: service.list_sources(conn, who))
    lines = [f"{s['key']}  [{s['kind']}] {s.get('path') or s['name']}  v{(s['head'] or {}).get('seq', '?')} "
             f"({s['address']}){'  confidential' if s['confidential'] else ''}" for s in rows]
    return ToolResult(_cap("\n".join(lines) or "The project has no sources."), f"{len(rows)} sources")


def tool_read_source(ctx: ToolContext, args: dict) -> ToolResult:
    key = str(args.get("source") or "").strip()
    if not key:
        raise ToolError("source is missing")
    out = _run(ctx, lambda conn, who: service.read(conn, who, key, selector=args.get("selector")))
    n = register_span(ctx, out)
    body = "\n".join(f"{p['no']:>5}| {p['text']}" for p in out["pieces"]) or _no_text(out)
    head = f"[Source {n}] {out['address']} ({out['source']['kind']}, {out['label']})"
    return ToolResult(_cap(f"{head}\n{body}"), out["address"])


def _no_text(out: dict) -> str:
    """An image has no text layer: what vision models said about the region, if anything."""
    said = [f"(vision model {v['model']}) {v['description']}" for v in out.get("vision") or []]
    return "\n".join(said) or "(no text layer: an image; a person or the vision judge checks it)"


def _search(conn, who, words: list[str]) -> list[dict]:
    hits: list[dict] = []
    for row in model.list_rows(conn, who.project_id):
        if row["kind"] not in ("code", "note", "web") or not row.get("head_version_id"):
            continue
        ver, resolver = model.version(conn, row), resolve.for_kind(row["kind"])
        units = (resolver.sentence_texts(ver) if row["kind"] == "web"
                 else ((f"L{no}", line) for no, line in enumerate(resolver.lines(ver), 1)))
        for selector, line in units:
            low = line.lower()
            if all(w in low for w in words):
                hits.append(service.read(conn, who, str(row["id"]), selector=selector))
                if len(hits) >= MAX_SEARCH_HITS:
                    return hits
    return hits


def tool_search_sources(ctx: ToolContext, args: dict) -> ToolResult:
    words = [w.lower() for w in re.findall(r"\S+", str(args.get("query") or ""))][:8]
    if not words:
        raise ToolError("query is missing")
    hits = _run(ctx, lambda conn, who: _search(conn, who, words))
    lines = [f"[Source {register_span(ctx, h)}] {h['address']}: {h['text'][:300]}" for h in hits]
    return ToolResult(_cap("\n".join(lines) or f"No source line contains {' '.join(words)!r}."),
                      f"{len(hits)} hits")


def read_address(ctx: ToolContext, text: str) -> int:
    """Register the span a source address names (after ``attach_evidence``); its number."""
    addr = address.parse(text)
    out = _run(ctx, lambda conn, who: service.read(conn, who, addr.target, version=addr.version,
                                                   selector=addr.selector))
    return register_span(ctx, out)


_DISPATCH.update({
    "list_sources": tool_list_sources,
    "read_source": tool_read_source,
    "search_sources": tool_search_sources,
})
