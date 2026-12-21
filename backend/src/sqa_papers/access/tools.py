"""The external-agent tools (PLAN §4), one plain function each, shared by REST and MCP.

``call(name, viewer, **args)`` is the only entry point: it opens a transaction, checks the tool's
scope and its arguments (against the signature, as MCP does), runs the tool, charges the budget and
writes ``audit_log`` (with the token's project) in that transaction: refusals are audited too, and a
call whose row cannot be written returns nothing. Text excerpts are capped (:mod:`.budget`); every
other field that carries paper text (captions, tables, equations, figure descriptions, the abstract,
verdict rationale) is charged through a :class:`~.budget.Meter`; figure pixels, outlines and verdict
labels are not.

Every token belongs to one project (``viewer.project_id``, REORG §1): paper tools see only that
project's non-confidential papers (:func:`sqa_papers.access.visibility.can_see_paper`), project
tools work on that project and take no project argument.
"""

from __future__ import annotations

import base64
import functools
import inspect
import re
import typing
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import TypeAdapter, ValidationError

from .. import agent_guide, db, llm_usage, papers
from ..auth.models import holds
from ..config import settings
from ..ingest import gaps
from . import audit, budget, items, references, search, verify, visibility
from .common import AccessError, Viewer, address, deep_link, jsonable, origin_of
from .resolve import find_papers, get_paper, require_ready, state_hint

MCP_IMAGE_PX = 1024
ANY_SCOPE = "any"  # a tool every token may call whatever its scopes: only the static agent guide


@dataclass
class Result:
    data: dict
    image: bytes | None = None
    charges: list[tuple[str | None, int]] = field(default_factory=list)  # (paper_id, chars)
    source_charges: list[tuple[str, int]] = field(default_factory=list)  # (source_id, chars)
    item_key: str | None = None
    # Slow follow-up work (LLM calls) run by ``call`` after the pooled connection is returned;
    # its dict is merged into ``data``.
    defer: Callable[[], dict] | None = None


@dataclass(frozen=True)
class Tool:
    name: str
    scope: str
    description: str
    fn: Callable[..., Result]


TOOLS: dict[str, Tool] = {}


def scope_allows(scopes, scope: str) -> bool:
    """Whether a token holding ``scopes`` may call a tool that needs ``scope``."""
    return scope == ANY_SCOPE or holds(scopes, scope)


def tool(name: str, scope: str, description: str):
    def wrap(fn: Callable[..., Result]) -> Callable[..., Result]:
        TOOLS[name] = Tool(name, scope, description, fn)
        return fn

    return wrap


def parameters(spec: Tool) -> list[inspect.Parameter]:
    """The tool's own parameters (without ``conn`` and ``viewer``), unannotated ones as ``str``: the
    one schema MCP serves (:mod:`sqa_papers.mcp_server`) and REST validates against."""
    hints = typing.get_type_hints(spec.fn)
    return [p.replace(annotation=hints.get(p.name, str))
            for p in list(inspect.signature(spec.fn).parameters.values())[2:]]


@functools.cache
def _validator(name: str) -> TypeAdapter:
    def bound(**kwargs) -> dict:
        return kwargs

    params = parameters(TOOLS[name])
    bound.__signature__ = inspect.Signature(params)
    bound.__annotations__ = {p.name: p.annotation for p in params}
    return TypeAdapter(bound)


def _type_name(annotation) -> str:
    text = getattr(annotation, "__name__", None) if not typing.get_args(annotation) else None
    return text or str(annotation).replace("typing.", "")


def accepted(name: str) -> str:
    """Tool ``name``'s arguments as one line (``claim_id: str (required), note: str = ''``): every 422
    names them, so an agent that guessed a name learns the right one."""
    out = []
    for p in parameters(TOOLS[name]):
        tail = " (required)" if p.default is inspect.Parameter.empty else f" = {p.default!r}"
        out.append(f"{p.name}: {_type_name(p.annotation)}{tail}")
    return ", ".join(out) or "none"


def validate_args(name: str, args: dict) -> dict:
    """``args`` checked and coerced against tool ``name``'s signature as FastMCP does for MCP (unknown
    names, missing or wrongly typed values → 422, naming the accepted arguments)."""
    try:
        return _validator(name).validate_python(args)
    except ValidationError as exc:
        wrong = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}"
                          for e in exc.errors(include_url=False, include_input=False))
        raise AccessError(f"bad arguments for {name}: {wrong}. Accepted arguments: {accepted(name)}",
                          "invalid", 422) from None


def _admit(name: str, viewer: Viewer, args: dict) -> tuple[Tool, dict]:
    spec = TOOLS.get(name)
    if spec is None:
        raise AccessError(f"Unknown tool {name!r}", "unknown_tool", 404)
    if viewer.external and not scope_allows(viewer.scopes, spec.scope):
        raise AccessError(f"Token lacks scope {spec.scope!r}", "forbidden", 403)
    return spec, validate_args(name, args)


def call(name: str, viewer: Viewer, /, **args) -> Result:
    """Run tool ``name`` for ``viewer``; raises ``AccessError`` on refusal (also audited). Its model
    calls are attributed to the viewer's project and user (``llm_usage``)."""
    with llm_usage.attribute(viewer.project_id, viewer.user_id, f"tool:{name}"):
        return _call(name, viewer, args)


def _call(name: str, viewer: Viewer, args: dict) -> Result:
    """The audit row is part of the call's transaction (ADR 3 §8): when it cannot be written
    (``audit.AuditFailed``) the transaction rolls back and the call returns nothing."""
    refusal: AccessError | None = None
    with db.connection() as conn:
        try:
            spec, kwargs = _admit(name, viewer, args)
            with conn.transaction():  # savepoint: the refusal's audit row must survive
                try:
                    result = spec.fn(conn, viewer, **kwargs)
                except (ValueError, TypeError) as exc:  # bad argument values → 422, not 500
                    raise AccessError(f"bad arguments for {name}: {exc}", "invalid", 422) from exc
        except AccessError as exc:
            refusal = exc
            audit.record(conn, viewer, name, status=exc.code, project_id=viewer.project_id,
                         detail={"args": args, "error": exc.detail, "http": exc.status})
        else:
            _audit(conn, viewer, name, args, result)
    if refusal is not None:
        raise refusal
    if result.defer is not None:
        result.data = jsonable({**result.data, **result.defer()})
        result.defer = None
    return result


def _audit(conn, viewer: Viewer, name: str, args: dict, result: Result) -> None:
    """One row per paper (and per source) the call returned text of, else one row for the call."""
    rows = [(p, None, c) for p, c in result.charges] + [(None, s, c) for s, c in result.source_charges]
    for paper_id, source_id, chars in rows or [(result.data.get("paper_id"), None, 0)]:
        audit.record(conn, viewer, name, paper_id=paper_id, item_key=result.item_key, chars=chars,
                     project_id=viewer.project_id, source_id=source_id,
                     detail={"args": args, "paper_ref": result.data.get("paper")})


# ── helpers ────────────────────────────────────────────────────────────────────────────

_PREFIX = {"figure": "fig", "table": "tab", "equation": "eq", "reference": "ref"}


def item_key(kind: str, value: str | int) -> str:
    """``3``, ``Figure 3``, ``fig:3`` or ``Fig. 3a`` → ``fig:3`` / ``fig:3a``."""
    text = str(value).strip()
    prefix = _PREFIX[kind]
    if text.startswith(prefix + ":"):
        return text
    match = re.search(r"([0-9]+[a-z]?|[A-Z](?:\.[0-9]+)?)\s*$", text)
    return f"{prefix}:{match.group(1) if match else text}"


def can_see(conn, viewer: Viewer, paper: dict | None) -> bool:
    return bool(paper) and visibility.can_see_paper(conn, viewer, str(paper["id"]))


def _paper(conn, viewer: Viewer, ident: str) -> tuple[dict, str]:
    paper = get_paper(conn, viewer, ident)
    return paper, require_ready(paper)


def _link(viewer: Viewer, paper_id, key: str | None = None) -> str:
    return deep_link(paper_id, key, viewer.project_id)


def _brief(viewer: Viewer, paper: dict) -> dict:
    authors = [a.get("name") for a in (paper.get("authors") or []) if isinstance(a, dict)]
    return {
        "ref": paper["ref"], "paper_id": paper["id"], "title": paper.get("title"),
        "authors": authors[:3] + (["et al."] if len(authors) > 3 else []), "year": paper.get("year"),
        "venue": paper.get("venue"), "state": paper["state"], "link": _link(viewer, paper["id"]),
        **_gaps(paper),
    }


def _gaps(paper: dict) -> dict:
    """What a partial analysis lacks and why (``ingest.gaps``); nothing for a complete one."""
    missing = gaps.missing_layers(paper)
    return {"missing_layers": missing, "note": gaps.note(paper)} if missing else {}


def _sentence(viewer: Viewer, paper: dict, row: dict) -> dict:
    loc = row.get("locator") or {}
    return {"key": row["key"], "address": address(paper["ref"], row["key"]), "text": row.get("text") or "",
            "page": loc.get("page"), "section": row.get("section_key"),
            "link": _link(viewer, paper["id"], row["key"])}


def _capped(conn, viewer: Viewer, paper: dict, rows: list[dict], extra: dict) -> Result:
    caps = budget.caps_for(conn, viewer, str(paper["id"]))
    kept, truncated, chars = budget.apply_caps([_sentence(viewer, paper, r) for r in rows], caps)
    data = {"paper": paper["ref"], "paper_id": paper["id"], **extra, "sentences": kept,
            "truncated": truncated}
    if truncated and viewer.external:
        data["note"] = "Excerpt capped for external agents; narrow the request or open the link."
    return Result(jsonable(data), charges=[(str(paper["id"]), chars)])


# ── the guide (static text, no paper data; sqa_papers.agent_guide) ──────────────────────


@tool(agent_guide.TOOL_NAME, ANY_SCOPE,
      "This platform's guide for agents (Markdown): token scopes, the rules for confidential papers, "
      "every tool with its arguments and the usual workflows. Read it first; every token may call it.")
def get_agent_guide(conn, viewer: Viewer) -> Result:
    return Result({"format": "markdown", "url": agent_guide.url(), "guide": agent_guide.text()})


# ── the project's papers ───────────────────────────────────────────────────────────────


def _project_paper_ids(conn, viewer: Viewer, ready_only: bool = False) -> list[str]:
    """The papers of the token's project the viewer may see (never confidential ones for tokens)."""
    if not viewer.project_id:
        return []
    ids = visibility.visible_paper_ids(conn, viewer)
    if not ready_only or not ids:
        return ids
    return [str(r["id"]) for r in conn.execute(
        "SELECT id FROM papers WHERE id = ANY(%s::uuid[]) AND state = 'ready' "
        "AND current_file_id IS NOT NULL",
        (ids,)).fetchall()]


@tool("find_paper", "read",
      "Find papers of the project by DOI, arXiv id, internal id, BibTeX key/title or free text.")
def find_paper(conn, viewer: Viewer, query: str, limit: int = 10) -> Result:
    rows = find_papers(conn, viewer, query, max(1, min(int(limit), 25))) if viewer.project_id else []
    return Result(jsonable({"query": query, "papers": [_brief(viewer, r) for r in rows]}))


@tool("register_paper", "register",
      "Add a paper to the project by DOI/arXiv id (or title). It starts confidential (capped excerpts "
      "only) unless you upload its PDF yourself with upload_paper_pdf(paper=…); without PDF it shows as "
      "missing in the project's related work for a human to upload; check paper_status later.")
def register_paper(conn, viewer: Viewer, identifier: str) -> Result:
    from ..writing import related

    if not viewer.project_id:
        raise AccessError("This token has no project.", "forbidden", 403)
    _project(conn, viewer, "editor", manuscript=False)  # adding papers needs the editor role (REORG §3)
    paper, added = related.add_by_identifier(conn, viewer.project_id, identifier, user_id=viewer.user_id,
                                             source="agent", by_agent=visibility.is_token(viewer))
    data = {**_brief(viewer, paper), "created": added, "hint": state_hint(paper["state"])}
    return Result(jsonable(data))


@tool("paper_status", "read",
      "Processing state of a paper (registered, pdf_uploaded, processing, ready, failed).")
def paper_status(conn, viewer: Viewer, paper: str) -> Result:
    row = get_paper(conn, viewer, paper)
    return Result(jsonable({**_brief(viewer, row), "hint": state_hint(row["state"])}))


@tool("paper_overview", "read",
      "Metadata, abstract, section outline and counts of figures/tables/equations/references.")
def paper_overview(conn, viewer: Viewer, paper: str) -> Result:
    row, file_id = _paper(conn, viewer, paper)
    data = {**_brief(viewer, row), "abstract": row.get("abstract"), "doi": row.get("doi"),
            "arxiv_id": row.get("arxiv_id"), "outline": items.outline(conn, file_id),
            "counts": items.counts(conn, file_id), "file_version": row.get("file_version")}
    return _metered(conn, viewer, row, data, ["abstract"])


def _metered(conn, viewer: Viewer, paper: dict, data: dict, fields: list[str],
             entries: list[dict] | None = None, item_key: str | None = None) -> Result:
    """``data`` with its paper-text ``fields`` (on ``data`` itself, or on each of ``entries``) charged
    against the budget (ADR 3 §8); fields beyond it are withheld."""
    meter = budget.meter_for(conn, viewer, str(paper["id"]))
    for target in [data] if entries is None else entries:
        for name in fields:
            meter.take(target, name)
    return Result(jsonable(data), charges=[(str(paper["id"]), meter.chars)], item_key=item_key)


_LISTED_TEXT = {"figure": ["caption"], "table": ["caption"], "equation": ["latex"], "reference": []}


def _list(conn, viewer: Viewer, paper: str, kind: str) -> Result:
    row, file_id = _paper(conn, viewer, paper)
    entries = items.list_items(conn, file_id, kind)
    for e in entries:
        e["address"] = address(row["ref"], e["key"])
    data = {"paper": row["ref"], "paper_id": row["id"], kind + "s": entries}
    if kind == "reference":  # none parsed in a partial analysis: say why rather than just []
        data.update(_gaps(row))
    return _metered(conn, viewer, row, data, _LISTED_TEXT[kind], entries=entries)


@tool("list_figures", "read", "Figures of a paper: key, label, caption, page.")
def list_figures(conn, viewer: Viewer, paper: str) -> Result:
    return _list(conn, viewer, paper, "figure")


@tool("list_tables", "read", "Tables of a paper: key, label, caption, page.")
def list_tables(conn, viewer: Viewer, paper: str) -> Result:
    return _list(conn, viewer, paper, "table")


@tool("list_equations", "read", "Numbered equations of a paper as LaTeX with page.")
def list_equations(conn, viewer: Viewer, paper: str) -> Result:
    return _list(conn, viewer, paper, "equation")


def _in_project(conn, viewer: Viewer) -> Callable[[dict | None], str | None]:
    """The project paper (its ref) a parsed reference is: DOI, arXiv id, or title and year (ADR 12 §5)."""
    if not viewer.project_id:
        return lambda _ref: None
    known = references.ProjectPapers(conn, viewer.project_id)
    return lambda ref: (known.match(ref) or {}).get("ref")


@tool("list_references", "read",
      "Parsed bibliography of a paper; `in_project` names the project paper a reference is (by DOI, "
      "arXiv id, or title and year).")
def list_references(conn, viewer: Viewer, paper: str) -> Result:
    result = _list(conn, viewer, paper, "reference")
    in_project = _in_project(conn, viewer)
    for ref in result.data["references"]:
        ref["in_project"] = in_project(ref.get("reference"))
    return result


# ── items ──────────────────────────────────────────────────────────────────────────────


def _item(conn, viewer: Viewer, paper: str, kind: str, value: str) -> tuple[dict, str, dict]:
    row, file_id = _paper(conn, viewer, paper)
    return row, file_id, items.get_item(conn, file_id, item_key(kind, value))


@tool("get_figure", "read",
      "One figure as an image (PNG) with caption and page. figure = 3, 'Figure 3' or 'fig:3'.")
def get_figure(conn, viewer: Viewer, paper: str, figure: str) -> Result:
    row, file_id, item = _item(conn, viewer, paper, "figure", figure)
    png = items.crop_png(conn, file_id, item, max_px=MCP_IMAGE_PX if viewer.external else None)
    data = {"paper": row["ref"], "paper_id": row["id"], "key": item["key"], "label": item["label"],
            "caption": item.get("caption"), "page": (item["locator"] or {}).get("page"),
            "description": (item.get("data") or {}).get("description"),
            "address": address(row["ref"], item["key"]), "link": _link(viewer, row["id"], item["key"])}
    result = _metered(conn, viewer, row, data, ["caption", "description"], item_key=item["key"])
    result.image = png
    return result


@tool("get_table", "read",
      "One table as Markdown cells with caption and page; include_image adds a PNG crop.")
def get_table(conn, viewer: Viewer, paper: str, table: str, include_image: bool = False) -> Result:
    row, file_id, item = _item(conn, viewer, paper, "table", table)
    data = {"paper": row["ref"], "paper_id": row["id"], "key": item["key"], "label": item["label"],
            "caption": item.get("caption"), "page": (item["locator"] or {}).get("page"),
            "markdown": items.table_markdown(item.get("data")) or item.get("text") or "",
            "address": address(row["ref"], item["key"]), "link": _link(viewer, row["id"], item["key"])}
    png = items.crop_png(conn, file_id, item, max_px=MCP_IMAGE_PX) if include_image else None
    result = _metered(conn, viewer, row, data, ["caption", "markdown"], item_key=item["key"])
    result.image = png
    return result


@tool("get_reference", "read", "One bibliography entry (ref = 12 or 'ref:12') with parsed fields.")
def get_reference(conn, viewer: Viewer, paper: str, ref: str) -> Result:
    row, _file_id, item = _item(conn, viewer, paper, "reference", ref)
    data = {"paper": row["ref"], "paper_id": row["id"], "key": item["key"], "raw": item.get("text"),
            "reference": item.get("data"), "in_project": _in_project(conn, viewer)(item.get("data")),
            "address": address(row["ref"], item["key"])}
    return Result(jsonable(data), item_key=item["key"])


@tool("search_paper", "read", "Sentences of one paper matching a query (hybrid search), with page and link.")
def search_paper(conn, viewer: Viewer, paper: str, query: str, k: int = 8) -> Result:
    row, file_id = _paper(conn, viewer, paper)
    hits = search.search_file(conn, file_id, query, k=max(1, min(int(k), 20)), quick=True)
    return _capped(conn, viewer, row, hits, {"query": query})


@tool("get_passage", "read",
      "Text of one item: a sentence key (s:412) with `around` neighbours, or a section key (sec:2.1). "
      "Capped for external agents.")
def get_passage(conn, viewer: Viewer, paper: str, item: str, around: int = 0) -> Result:
    row, file_id = _paper(conn, viewer, paper)
    key = item.split("#", 1)[-1].strip()
    if key.startswith("s:"):
        rows = items.sentence_window(conn, file_id, key, max(0, min(int(around), 5)))
    elif key.startswith("sec:"):
        rows = items.sentences_of_section(conn, file_id, key)
    else:
        found = items.get_item(conn, file_id, key)
        rows = [found]
    result = _capped(conn, viewer, row, rows, {"item": key})
    result.item_key = key
    return result


@tool("find_statement", "read",
      "Locate a quoted sentence in a paper (fuzzy); returns its key, page and link.")
def find_statement(conn, viewer: Viewer, paper: str, text: str) -> Result:
    row, file_id = _paper(conn, viewer, paper)
    match = items.find_statement(conn, file_id, text)
    if not match:
        return Result(jsonable({"paper": row["ref"], "paper_id": row["id"], "found": False}))
    result = _capped(conn, viewer, row, match["sentences"], {"found": True, "score": match["score"]})
    result.item_key = match["sentences"][0]["key"]
    return result


# ── verification ───────────────────────────────────────────────────────────────────────


@tool("verify_claim", "verify",
      "Check a claim against one paper: supported | partially | refuted | not_found with evidence "
      "quotes and links. Waits up to ~60 s, else returns job_id for verify_status.")
def verify_claim(conn, viewer: Viewer, paper: str, claim: str) -> Result:
    row, file_id = _paper(conn, viewer, paper)
    _check_verify_rate(conn, viewer)
    text = claim.strip()[:2000]

    def run() -> dict:
        out = verify.verify_or_job(dict(row), file_id, text, user_id=viewer.user_id,
                                   project_id=viewer.project_id)
        return _charge_evidence(viewer, str(row["id"]), out)

    # The judge and the wait (up to VERIFY_WAIT_SECONDS) run after ``call`` released the connection.
    return Result(jsonable({"paper": row["ref"], "paper_id": row["id"]}), defer=run)


@tool("verify_status", "verify", "Result of a verify_claim job that took longer than the wait.")
def verify_status(conn, viewer: Viewer, job_id: int) -> Result:
    def paper_ok(paper_id: str | None) -> bool:
        return bool(paper_id) and can_see(conn, viewer, papers.get(conn, paper_id))

    out = verify.job_status(int(job_id), paper_ok, viewer.user_id)
    paper_id = out.get("paper_id")
    if out.get("status") != "done" or not paper_id:
        return Result(jsonable(out))
    meter = budget.meter_for(conn, viewer, paper_id)
    return Result(jsonable(budget.charge_verdict(out, meter)), charges=[(paper_id, meter.chars)])


VERIFY_EVIDENCE_TOOL = "verify_claim:evidence"


def _check_verify_rate(conn, viewer: Viewer) -> None:
    """At most ``VERIFY_PER_HOUR`` verify_claim calls per user and hour (all tokens together)."""
    if not viewer.external:
        return
    row = conn.execute(
        "SELECT count(*) AS n FROM audit_log WHERE user_id = %s AND token_id IS NOT NULL "
        "AND tool = 'verify_claim' AND at > now() - interval '1 hour'",
        (viewer.user_id,),
    ).fetchone()
    if int(row["n"]) >= settings.verify_per_hour:
        raise AccessError("Too many verify_claim calls in the last hour; try again later.",
                          "rate_limited", 429)


def _charge_evidence(viewer: Viewer, paper_id: str, out: dict) -> dict:
    """Charge the verdict's paper text (quotes, rationale, dropped evidence) against the budget; text
    beyond it is withheld (the label stays). Check, charge and audit row share one transaction."""
    if not viewer.external or out.get("status") in ("running", "failed"):
        return out
    with db.connection() as conn:
        budget.lock_user(conn, viewer)
        meter = budget.meter_for(conn, viewer, paper_id)
        out = budget.charge_verdict(out, meter)
        audit.record(conn, viewer, VERIFY_EVIDENCE_TOOL, paper_id=paper_id, chars=meter.chars,
                     detail={"job_id": out.get("job_id"), "paper_ref": out.get("paper")})
    return out


# ── search over the project's papers ───────────────────────────────────────────────────


@tool("search_papers", "read",
      "Search all analysed papers of the project (hybrid search); best sentences with paper and link.")
def search_papers(conn, viewer: Viewer, query: str, k: int = 10) -> Result:
    ids = _project_paper_ids(conn, viewer, ready_only=True)
    hits = search.search_papers(conn, ids, query, k=max(1, min(int(k), 20))) if ids else []
    out, charges, used = [], {}, 0
    for hit in hits:
        pid = str(hit["paper_id"])
        paper = papers.get(conn, pid)
        try:
            caps = budget.caps_for(conn, viewer, pid)
        except AccessError:
            continue
        kept, _, chars = budget.apply_caps([_sentence(viewer, paper, hit)], caps)
        if not kept or len(out) >= caps.max_sentences or used + chars > caps.max_chars:
            break
        out.append({**kept[0], "paper": paper["ref"], "title": paper.get("title")})
        charges[pid] = charges.get(pid, 0) + chars
        used += chars
    return Result(jsonable({"query": query, "sentences": out}), charges=list(charges.items()) or [(None, 0)])


def image_b64(result: Result) -> str | None:
    return base64.b64encode(result.image).decode() if result.image else None


# ── the token's project (scopes projects:read / projects:write) ────────────────────────
# The token acts as its user inside its own project: membership is required (else not_found) and
# writes need the editor role. Edits are direct (no suggestions), origin 'token', attributed in
# ydoc_updates and git history. Project text is the user's own writing, not library text, so it is
# not charged; paper tools keep their caps. File and build tools need a manuscript.

MAX_WRITE_CHARS = 2_000_000


def _project(conn, viewer: Viewer, min_role: str = "viewer", *, manuscript: bool = True):
    from ..writing import project as wp

    if not viewer.project_id:
        raise AccessError("This token has no project.", "not_found", 404)
    row = conn.execute("SELECT id, slug, title, manuscript FROM projects WHERE id = %s",
                       (viewer.project_id,)).fetchone()
    if row is None:
        raise AccessError("Project not found", "not_found", 404)
    role = wp.require_member(conn, str(row["id"]), viewer.user_id, min_role)
    if manuscript and not row["manuscript"]:
        raise AccessError("This project has no manuscript (related work only).", "no_manuscript", 409)
    who = wp.Who(project_id=str(row["id"]), role=role, user_id=viewer.user_id, token_id=viewer.token_id,
                 share_link_id=viewer.share_link_id,
                 origin=origin_of(viewer.token_id, viewer.share_link_id, viewer.user_id))
    return row, who


def _project_result(who, data: dict, defer: Callable[[], dict] | None = None) -> Result:
    return Result(jsonable({"project_id": who.project_id, **data}), defer=defer)


@tool("get_project", "projects:read",
      "The token's project: title, your role, whether it has a manuscript, number of papers.")
def get_project(conn, viewer: Viewer) -> Result:
    row, who = _project(conn, viewer, manuscript=False)
    count = len(_project_paper_ids(conn, viewer))
    return _project_result(who, {"title": row["title"], "slug": row["slug"], "role": who.role,
                                 "manuscript": row["manuscript"], "paper_count": count,
                                 "git_clone_url": f"{settings.public_base_url}/git/{row['slug']}.git"})


@tool("list_project_files", "projects:read",
      "Files of the project's manuscript (path, kind, generated = read-only).")
def list_project_files(conn, viewer: Viewer) -> Result:
    from ..writing import agent

    _row, who = _project(conn, viewer)
    return _project_result(who, {"files": agent.list_files(conn, who.project_id)})


@tool("read_project_file", "projects:read",
      "Lines of a project text file (1-based, inclusive; at most 400 lines / 40k chars per call) and the "
      "file's `sha256` (its version, for expected_sha256).")
def read_project_file(conn, viewer: Viewer, path: str, start_line: int = 1,
                      end_line: int | None = None) -> Result:
    from ..writing import agent

    _row, who = _project(conn, viewer)
    return _project_result(who, agent.read_lines(conn, who.project_id, path, start_line, end_line))


@tool("write_project_file", "projects:write",
      "Replace the whole content of a project text file (created if missing). Applied as a minimal diff "
      "so comments and claims survive; generated files are read-only. Pass the `sha256` from "
      "read_project_file as `expected_sha256` so a concurrent edit is not overwritten (conflict instead).")
def write_project_file(conn, viewer: Viewer, path: str, content: str,
                       expected_sha256: str | None = None) -> Result:
    from ..writing import agent

    if len(content) > MAX_WRITE_CHARS:
        raise AccessError("content is too large", "too_large", 413)
    _row, who = _project(conn, viewer, "editor")
    return _project_result(who, agent.write_file(conn, who, path, content, expected_sha256))


@tool("edit_project_file", "projects:write",
      "Exact find/replace in a project text file: `find` must occur exactly once (else no_match / "
      "ambiguous, nothing changes); edits elsewhere in the file meanwhile are kept. `expected_sha256` "
      "(optional) refuses if the file changed at all since read_project_file.")
def edit_project_file(conn, viewer: Viewer, path: str, find: str, replace: str,
                      expected_sha256: str | None = None) -> Result:
    from ..writing import agent

    _row, who = _project(conn, viewer, "editor")
    return _project_result(who, agent.edit_file(conn, who, path, find, replace, expected_sha256))


@tool("edit_project_files", "projects:write",
      "Several exact find/replace edits, across files, applied all or none: `edits` = "
      "[{path, find, replace}, …] (at most 200). Every `find` must occur exactly once in its file as it is "
      "before the call, and edits of one file must not overlap; otherwise nothing changes (the error names "
      "the edit). `expected_sha256` (optional): {path: sha256 from read_project_file}. Claims and comments "
      "stay attached as with edit_project_file.")
def edit_project_files(conn, viewer: Viewer, edits: list[dict],
                       expected_sha256: dict[str, str] | None = None) -> Result:
    from ..writing import agent

    _row, who = _project(conn, viewer, "editor")
    return _project_result(who, agent.edit_files(conn, who, edits, expected_sha256))


@tool("compile_project", "projects:read",
      "Compile the project's main file, or the root document `main_path` (see list_compile_targets). "
      "wait=true (default): blocks up to ~90 s and returns the build with status and diagnostics; "
      "wait=false: returns at once with the running (or reused) build; poll get_project_build. "
      "Unchanged sources return the existing build.")
def compile_project(conn, viewer: Viewer, main_path: str | None = None, wait: bool = True) -> Result:
    from ..writing import agent_builds

    _row, who = _project(conn, viewer)
    return _project_result(who, {}, defer=lambda: {"build": agent_builds.compile_build(who, main_path, wait)})


@tool("get_project_build", "projects:read",
      "A build of the project: status (running, success, failed, error, timeout), counts, diagnostics, "
      "artifact URLs. Default: the newest build of the main file or of `main_path`; `number` picks one.")
def get_project_build(conn, viewer: Viewer, number: int | None = None,
                      main_path: str | None = None) -> Result:
    from ..writing import agent_builds

    _row, who = _project(conn, viewer)
    return _project_result(who, {"build": agent_builds.build_info(conn, who, number, main_path)})


@tool("get_project_diagnostics", "projects:read",
      "Errors and warnings of the latest build of the main file (or of the root document `main_path`).")
def get_project_diagnostics(conn, viewer: Viewer, main_path: str | None = None) -> Result:
    from ..writing import agent, agent_builds

    _row, who = _project(conn, viewer)
    if not main_path:
        return _project_result(who, agent.diagnostics(conn, who.project_id))
    try:
        build = agent_builds.build_info(conn, who, None, main_path)
    except AccessError:
        return _project_result(who, {"build": None, "diagnostics": [], "hint": "No build yet; compile it."})
    return _project_result(who, {"build": {k: v for k, v in build.items() if k != "diagnostics"},
                                 "diagnostics": build["diagnostics"]})


@tool("get_project_build_log", "projects:read",
      "Raw log of a build (LaTeX .log, BibTeX/Biber .blg, latexmk output), 100k characters per call from "
      "`offset` (next_offset continues). Default: the newest build of the main file or `main_path`.")
def get_project_build_log(conn, viewer: Viewer, number: int | None = None, main_path: str | None = None,
                          offset: int = 0) -> Result:
    from ..writing import agent_builds

    _row, who = _project(conn, viewer)
    return _project_result(who, agent_builds.build_log(conn, who, number, main_path, offset))


@tool("get_project_pdf", "projects:read",
      "The compiled PDF of the project's manuscript (base64, at most 25 MB). Default: the newest build of "
      "the main file or `main_path`; `number` picks a build.")
def get_project_pdf(conn, viewer: Viewer, number: int | None = None, main_path: str | None = None) -> Result:
    from ..writing import agent_builds

    _row, who = _project(conn, viewer)
    return _project_result(who, agent_builds.build_pdf(conn, who, number, main_path))


@tool("list_compile_targets", "projects:read",
      "Root documents the project can compile: the main file (main=true) and every other .tex file with "
      "\\documentclass (e.g. other versions); pass one as main_path to compile_project.")
def list_compile_targets(conn, viewer: Viewer) -> Result:
    from ..writing import agent_builds

    _row, who = _project(conn, viewer)
    return _project_result(who, agent_builds.targets(conn, who))


@tool("set_project_main_file", "projects:write",
      "Make a root document (see list_compile_targets) the project's main file (editor role).")
def set_project_main_file(conn, viewer: Viewer, path: str) -> Result:
    from ..writing import agent_builds

    _row, who = _project(conn, viewer, "editor")
    return _project_result(who, agent_builds.set_main_file(conn, who, path))


@tool("get_project_word_count", "projects:read",
      "Word count (texcount) of the main file or the root document `main_path` and everything it "
      "\\inputs: words, headers, captions, formulas, per file.")
def get_project_word_count(conn, viewer: Viewer, main_path: str | None = None) -> Result:
    from ..writing import agent_builds

    _row, who = _project(conn, viewer)
    return _project_result(who, {}, defer=lambda: agent_builds.word_count(who, main_path))


@tool("list_project_claims", "projects:read",
      "Claims of the project: anchored passage (path, quote), kind, cite keys, status, evidence (address, "
      "locator and the item's text; a confidential paper's or source's text is charged against your "
      "excerpt budget for it and marked text_withheld once that is used up; cited_as: how the compiled PDF "
      "cites the paper, e.g. [10], null if it does not), review state and the "
      "checker's verdict. Link every sentence about the literature (link_evidence).")
def list_project_claims(conn, viewer: Viewer) -> Result:
    from ..builds import cite_labels
    from ..writing import claims

    _row, who = _project(conn, viewer, manuscript=False)
    charger = budget.EvidenceCharger(conn, viewer)
    rows = claims.list_claims(conn, who.project_id, external=viewer.external,
                              guest=visibility.is_guest(viewer), reveal=charger)
    labels = cite_labels.of_papers(conn, who.project_id)
    for ev in (e for c in rows for e in c["evidence"] if e.get("type") == "paper"):
        ev["cited_as"] = labels.get(str(ev["paper_id"]))
    result = _project_result(who, {"claims": rows})
    result.charges, result.source_charges = charger.charges(), charger.source_charges()
    return result


@tool("add_claim_evidence", "projects:write",
      "Link an item of a project paper (address ref#key, or paper + item_key) or a span of a project source "
      "(src:<key>[@<version>]#<selector>, file:<path>#L10-L42) as evidence to a claim. "
      "Link every sentence about the literature; link_evidence does it by sentence text.")
def add_claim_evidence(conn, viewer: Viewer, claim: str, paper: str,
                       item_key: str | None = None, note: str = "") -> Result:
    from ..writing import claims

    _row, who = _project(conn, viewer, "editor", manuscript=False)
    added = claims.add_evidence(conn, who, claim, paper, item_key, note)
    result = _project_result(who, {"claim": claim, **added})
    result.item_key = added.get("item_key")
    return result


@tool("cite_item", "projects:write",
      "Cite an item of a project paper in a .tex file: inserts \\cite{key} right after the unique text "
      "`after` (or at `offset`), appending to a \\cite directly before it, gives the paper its BibTeX key, "
      "and links the sentence as a claim with the item as evidence (an existing claim there gets the "
      "evidence). `quote`: insert the item's text as a quotation before the cite (charged like an "
      "excerpt). Returns key, claim id and the inserted range.")
def cite_item(conn, viewer: Viewer, path: str, paper: str, item_key: str | None = None,
              after: str | None = None, offset: int | None = None, quote: bool = False) -> Result:
    from ..writing import citing

    _row, who = _project(conn, viewer, "editor")
    if quote:  # the quotation puts library text into a file the agent can read: charged like an excerpt
        left = budget.remaining_chars(conn, viewer, str(get_paper(conn, viewer, paper)["id"]))
        if left is not None and left < citing.MAX_QUOTE_CHARS:
            raise AccessError("The excerpt budget for this paper is used up; cite without quote.",
                              "budget_exhausted", 429)
    out = citing.cite_item(conn, who, path=path, paper=paper, item_key=item_key, after=after, offset=offset,
                           quote=bool(quote))
    result = _project_result(who, out)
    result.item_key = out["item_key"]
    result.charges = [(out["paper_id"], out["quoted_chars"])]
    return result


# ── a project paper's BibTeX entry (writing/paper_bib.py; same rules as the paper's BibTeX dialog) ──


def _paper_bib(conn, viewer: Viewer, paper: str, min_role: str = "viewer"):
    _row, who = _project(conn, viewer, min_role, manuscript=False)
    return who, str(get_paper(conn, viewer, paper)["id"])


@tool("get_paper_bibtex", "projects:read",
      "BibTeX entry of a project paper exactly as in sqa-refs.bib (mode managed: editable; mode user: "
      "defined in the user .bib `bib_path` at `line`), its key, whether it is overridden and cited.")
def get_paper_bibtex(conn, viewer: Viewer, paper: str) -> Result:
    from ..writing import paper_bib

    who, paper_id = _paper_bib(conn, viewer, paper)
    return _project_result(who, paper_bib.get(conn, who, paper_id))


@tool("set_paper_bibtex", "projects:write",
      "Replace a project paper's entry in sqa-refs.bib with `bibtex` (exactly one entry; this project only). "
      "A new key must be free; a cited key changes only with rename_citations=true, which rewrites its "
      "\\cite keys in every .tex file (else key_cited, nothing changes).")
def set_paper_bibtex(conn, viewer: Viewer, paper: str, bibtex: str, rename_citations: bool = False) -> Result:
    from ..writing import paper_bib

    who, paper_id = _paper_bib(conn, viewer, paper, "editor")
    return _project_result(who, paper_bib.save(conn, who, paper_id, bibtex,
                                               rename_citations=bool(rename_citations)))


@tool("reset_paper_bibtex", "projects:write",
      "Drop a project paper's own BibTeX entry: it is generated from the paper's metadata again (same key).")
def reset_paper_bibtex(conn, viewer: Viewer, paper: str) -> Result:
    from ..writing import paper_bib

    who, paper_id = _paper_bib(conn, viewer, paper, "editor")
    return _project_result(who, paper_bib.reset(conn, who, paper_id))


# The remaining project tools (files, literature, review, history, SyncTeX, settings) live in
# ``access.project_tools`` and register themselves here; docs/develop/agent-parity.md lists them all.
# Linking sentences to evidence and following their verification: ``access.verify_tools``; the passages of a
# cited work (ADR 12 §6): ``access.cited_quote_tools``.
from . import cited_quote_tools, project_tools, verify_tools  # noqa: E402, F401
