"""Project chat tools: the manuscript tools a chat gets when its project has a manuscript.

Every chat belongs to a project; its scope is the project's papers (:func:`.scope.load_scope`).
When the project has a manuscript, the agent also reads the project's files and build results, links claims
to evidence and *proposes* edits: ``propose_edit`` creates a suggestion the user accepts or
rejects in the Review panel. There is deliberately no tool that writes project text
(guarded by ``test_writing_the_project_agent_cannot_write_directly.py``).

Every call re-checks the chat owner's project membership; ``propose_edit`` and
``attach_evidence`` need the commenter role. A new suggestion is announced on the chat's SSE
stream as ``{"type": "suggestion", "id", "path", "status": "pending"}`` (the project event
stream sends ``suggestions`` as well).
"""

from __future__ import annotations

from .. import db
from ..access.common import AccessError
from ..sources.address import is_source_address, join
from ..writing import agent, claims, evidence
from ..writing import project as P
from . import scope as S
from . import source_tools, sources
from .tools import _DISPATCH, MAIN_TOOLS, SCHEMAS, ToolContext, ToolError, ToolResult, _cap, _fn, _int

READ_LINES_DEFAULT = 200
_PATH = {"type": "string", "description": "project-relative path, e.g. main.tex or sections/intro.tex"}

SCHEMAS.update({
    "list_project_files": _fn("list_project_files", "List the files of the writing project.", {}),
    "read_project_file": _fn(
        "read_project_file",
        "Read lines of a project text file (1-based, inclusive; at most 400 lines per call).",
        {"path": _PATH, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}}, ["path"]),
    "search_project": _fn(
        "search_project", "grep over the project's text files (case-insensitive regex) → path:line: text.",
        {"query": {"type": "string"}}, ["query"]),
    "get_diagnostics": _fn("get_diagnostics", "Errors and warnings of the latest LaTeX build.", {}),
    "compile": _fn("compile", "Compile the project now and return status and diagnostics.", {}),
    "list_claims": _fn("list_claims", "The project's claims: status, cite keys, evidence addresses.", {}),
    "attach_evidence": _fn(
        "attach_evidence",
        "Link evidence (a paper item such as s:12 or fig:3, or a source span) to a claim: give `claim` (id) "
        "or `path` + `quote` (exact unique text of the project; a claim is created there if none covers it).",
        {"claim": {"type": "string"}, "path": _PATH, "quote": {"type": "string"},
         "paper": {"type": "string", "description": "P<n>, paper ref or id; or a source: src:<key> "
                                                    "(item_key = its selector, e.g. L10-L42)"},
         "item_key": {"type": "string"}, "note": {"type": "string"}}, ["paper", "item_key"]),
    "propose_edit": _fn(
        "propose_edit",
        "Propose an edit for the user to accept or reject (never applied directly). `find` must be the "
        "exact current text and occur exactly once in the file; `replace` is the new text. `evidence`: for "
        "EVERY sentence of `replace` that states something about the literature, the sentence (exact text "
        "of `replace`) and the item address (ref#key) supporting it; they are linked as claims on accept "
        "and a person verifies each link.",
        {"path": _PATH, "find": {"type": "string"}, "replace": {"type": "string"},
         "rationale": {"type": "string"},
         "evidence": {"type": "array", "items": {"type": "object", "properties": {
             "sentence": {"type": "string"}, "address": {"type": "string",
                                                         "description": "ref#key, or P<n>#key"}},
             "required": ["sentence", "address"]}}}, ["path", "find", "replace"]),
})
PROJECT_TOOLS = ["list_project_files", "read_project_file", "search_project", "get_diagnostics", "compile",
                 "list_claims", "attach_evidence", "propose_edit"]


def tool_names(manuscript: bool) -> list[str]:
    """The chat's tools: the paper and source tools always, the project tools when the project has a
    manuscript."""
    base = MAIN_TOOLS + source_tools.SOURCE_TOOLS
    return base + PROJECT_TOOLS if manuscript else base


def has_manuscript(project_id: str | None) -> bool:
    if not project_id:
        return False
    with db.connection() as conn:
        row = conn.execute("SELECT manuscript FROM projects WHERE id = %s", (str(project_id),)).fetchone()
    return bool(row and row["manuscript"])


def _who(conn, ctx: ToolContext, min_role: str = "viewer") -> P.Who:
    if not ctx.project_id:
        raise ToolError("this chat is not attached to a project")
    try:
        role = P.require_member(conn, ctx.project_id, ctx.owner_id, min_role)
    except AccessError as exc:
        raise ToolError(exc.detail) from exc
    return P.Who(project_id=str(ctx.project_id), role=role, user_id=ctx.owner_id, origin="agent")


def _run(ctx: ToolContext, min_role: str, fn):
    """Run ``fn(conn, who)`` in one transaction; access errors become readable tool errors."""
    try:
        with db.connection() as conn:
            return fn(conn, _who(conn, ctx, min_role))
    except AccessError as exc:
        raise ToolError(exc.detail) from exc


def tool_list_project_files(ctx: ToolContext, args: dict) -> ToolResult:
    rows = _run(ctx, "viewer", lambda conn, who: agent.list_files(conn, who.project_id))
    lines = [f"{r['path']}{'/' if r['kind'] == 'folder' else ''}"
             + (f"  [generated: {r['generated']}, read-only]" if r["generated"] else "") for r in rows]
    return ToolResult(_cap("\n".join(lines) or "(no files)"), f"{len(rows)} files")


def tool_read_project_file(ctx: ToolContext, args: dict) -> ToolResult:
    path = str(args.get("path") or "").strip()
    if not path:
        raise ToolError("path is missing")
    start = _int(args.get("start_line"), 1, 1, 10_000_000)
    end = _int(args.get("end_line"), start + READ_LINES_DEFAULT - 1, start, 10_000_000)
    out = _run(ctx, "viewer", lambda conn, who: agent.read_lines(conn, who.project_id, path, start, end))
    numbered = "\n".join(f"{n:>5}  {line}" for n, line in
                         enumerate(out["text"].split("\n"), out["start_line"]))
    more = f"\n… file has {out['total_lines']} lines" if out["end_line"] < out["total_lines"] else ""
    head = f"{out['path']} lines {out['start_line']}-{out['end_line']} of {out['total_lines']}:\n"
    return ToolResult(_cap(head + numbered + more), f"{out['path']}:{out['start_line']}-{out['end_line']}")


def tool_search_project(ctx: ToolContext, args: dict) -> ToolResult:
    query = str(args.get("query") or "")
    hits = _run(ctx, "viewer", lambda conn, who: agent.search(conn, who.project_id, query))
    lines = [f"{h['path']}:{h['line']}: {h['text']}" for h in hits]
    return ToolResult(_cap("\n".join(lines) or f"No line matches {query!r}."), f"{len(hits)} hits")


def _diag_lines(diags: list[dict]) -> list[str]:
    out = []
    for d in diags:
        where = f"{d.get('file') or d.get('path') or '?'}:{d.get('line') or '?'}"
        out.append(f"[{d.get('severity') or d.get('level') or 'info'}] {where}: {d.get('message') or ''}")
    return out


def tool_get_diagnostics(ctx: ToolContext, args: dict) -> ToolResult:
    out = _run(ctx, "viewer", lambda conn, who: agent.diagnostics(conn, who.project_id))
    build = out.get("build")
    if not build:
        return ToolResult(out.get("hint") or "No build yet.", "no build")
    head = f"Build #{build.get('number')}: {build.get('status')} {build.get('counts') or ''}"
    return ToolResult(_cap("\n".join([head, *_diag_lines(out["diagnostics"])])), str(build.get("status")))


def tool_compile(ctx: ToolContext, args: dict) -> ToolResult:
    who = _run(ctx, "viewer", lambda conn, who: who)
    try:
        build = agent.compile_project(who)
    except AccessError as exc:
        raise ToolError(exc.detail) from exc
    head = f"Build #{build.get('number')}: {build.get('status')} {build.get('counts') or ''}"
    return ToolResult(_cap("\n".join([head, *_diag_lines(build.get("diagnostics") or [])])),
                      str(build.get("status")))


def tool_list_claims(ctx: ToolContext, args: dict) -> ToolResult:
    rows = _run(ctx, "viewer", lambda conn, who: claims.list_claims(conn, who.project_id, with_text=False))
    lines = []
    for c in rows:
        a = c.get("anchor") or {}
        ev = ", ".join(e["address"] for e in c["evidence"]) or "no evidence"
        keys = f" cites {', '.join(c['cite_keys'])}" if c["cite_keys"] else ""
        rv = c.get("review") or {}
        note = f" — reviewer note: {rv['note'][:300]}" if rv.get("note") else ""
        lines.append(f"- claim {c['id']} [{c['status']}; review {rv.get('status', 'unverified')}] "
                     f"{a.get('path')}: \"{(a.get('quote') or '')[:200]}\"{keys} → {ev}{note}")
    return ToolResult(_cap("\n".join(lines) or "No claims yet."), f"{len(rows)} claims")


def _scope_paper(ctx: ToolContext, value) -> str:
    """A paper id for an evidence reference: from the chat scope (P<n>, ref, id), else as given
    (evidence accepts only papers of the project)."""
    try:
        return str(ctx.scope.resolve(value)["id"])
    except LookupError:
        return str(value or "")


def tool_attach_evidence(ctx: ToolContext, args: dict) -> ToolResult:
    key = str(args.get("item_key") or "").strip()
    raw = str(args.get("paper") or "").strip()
    paper = raw if is_source_address(raw) else _scope_paper(ctx, raw)

    def run(conn, who: P.Who) -> tuple[str, dict]:
        claim_id = str(args.get("claim") or "").strip()
        if not claim_id:
            path, quote = str(args.get("path") or ""), str(args.get("quote") or "")
            if not path or not quote:
                raise ToolError("give `claim` or `path` + `quote`")
            claim_id = agent.claim_at(conn, who, path, quote)
        added = claims.add_evidence(conn, who, claim_id, paper, key, str(args.get("note") or ""))
        if added.get("type") == "source":
            return claim_id, added
        _, item = evidence.resolve_item(conn, who.project_id, added["paper_id"], added["item_key"])
        return claim_id, {**added, "item": item}

    claim_id, added = _run(ctx, "commenter", run)
    if added.get("type") == "source":
        n = source_tools.read_address(ctx, added["address"])
    else:
        it = S.norm_item(added["item"], {"id": added["paper_id"], "ref": added["paper_ref"]})
        n = sources.register(ctx.reg, {**it, "quote": it.get("text") or ""})
    text = f"Evidence {added['address']} attached to claim {claim_id} [Source {n}]."
    return ToolResult(text, added["address"])


def _evidence_links(ctx: ToolContext, raw) -> list[dict]:
    """``[{sentence, address}]`` with ``P<n>`` paper numbers of the chat resolved to paper refs."""
    out = []
    for link in raw if isinstance(raw, list) else []:
        if not isinstance(link, dict):
            continue
        paper, _, key = str(link.get("address") or "").partition("#")
        try:
            paper = paper if is_source_address(paper) else str(ctx.scope.resolve(paper)["ref"])
        except LookupError:
            pass
        address = join(paper, key)
        out.append({"sentence": str(link.get("sentence") or ""), "address": address})
    return out


def tool_propose_edit(ctx: ToolContext, args: dict) -> ToolResult:
    path = str(args.get("path") or "").strip()
    find, replace = args.get("find"), args.get("replace")
    if not path or not isinstance(find, str) or not isinstance(replace, str):
        raise ToolError("path, find and replace are required")
    rationale = str(args.get("rationale") or "")
    links = _evidence_links(ctx, args.get("evidence"))
    sug = _run(ctx, "commenter", lambda conn, who: agent.propose_edit(
        conn, who, path, find, replace, rationale, chat_id=ctx.chat_id, turn_id=ctx.turn_id, evidence=links))
    ev = {"type": "suggestion", "id": str(sug["id"]), "path": path, "status": sug["status"],
          "turn_id": ctx.turn_id}
    text = (f"Suggestion {sug['id']} created for {path} (pending). The user accepts or rejects it in "
            "the Review panel; the file is unchanged until then.")
    return ToolResult(text, f"suggestion for {path}", [ev])


_DISPATCH.update({
    "list_project_files": tool_list_project_files,
    "read_project_file": tool_read_project_file,
    "search_project": tool_search_project,
    "get_diagnostics": tool_get_diagnostics,
    "compile": tool_compile,
    "list_claims": tool_list_claims,
    "attach_evidence": tool_attach_evidence,
    "propose_edit": tool_propose_edit,
})
