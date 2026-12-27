"""MCP server for external agents (FastMCP, stateless Streamable HTTP, mounted at ``/mcp``).

Auth: ``Authorization: Bearer sqa_pat_…`` — the same project tokens as the REST mirror,
checked by :func:`sqa_papers.auth.tokens.principal_for_token`; every tool works inside the
token's project. The MCP tools are generated
from :data:`sqa_papers.access.tools.TOOLS`, so REST and MCP never drift apart; each tool
needs its scope on the token. ``get_figure`` (and ``get_table`` with ``include_image``)
return the PNG as MCP image content next to the JSON.

The ``instructions`` sent at initialize are a short summary that points to the full guide for agents
(:mod:`sqa_papers.agent_guide`): the tool ``get_agent_guide`` (any scope), the resource
``sqa://agent-guide`` and ``GET /api/v1/agent/guide``.
"""

from __future__ import annotations

import inspect
import json

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from fastmcp.utilities.types import Image
from mcp.types import TextContent
from starlette.concurrency import run_in_threadpool

from . import agent_guide
from .access import tools as agent_tools
from .access.common import AccessError, Viewer
from .auth import tokens
from .config import settings

try:  # fastmcp ≥ 3
    from fastmcp.tools import ToolResult
except ImportError:  # pragma: no cover - fastmcp 2.x
    from fastmcp.tools.tool import ToolResult

INSTRUCTIONS = """SQA Paper Tool: the papers and the manuscript of ONE project (the project this
token was created in; no tool takes a project argument).
Read the full guide first (token scopes, rules for confidential papers, every tool with its arguments,
workflows): tool get_agent_guide (every token may call it), resource {resource}, or GET {url} with
this token as Bearer.
Papers: find_paper / list_project_papers (search_papers across them) → paper_overview → lists →
get_figure / get_table / search_paper / get_passage. A paper the project holds openly can be read
whole (get_paper_text, get_paper_pdf); a paper marked confidential only in capped excerpts that count
against a per-paper budget. Questions about any paper, confidential or not, and summaries always work and
cost no budget: ask_paper(paper, question). Cite by `address` (e.g.
arxiv:2401.01234#fig:3) and give the user the `link`. register_paper / upload_paper_pdf /
import_bibtex add literature.
Manuscript (projects:read / projects:write): get_project → list_project_files → read_project_file
(note its sha256) → edit_project_file (unique find) or write_project_file(expected_sha256) — edits go
live and are attributed to you; upload_project_file for figures; search_project / replace_in_project;
cite_item links a \\cite with its evidence; compile_project → get_project_diagnostics →
find_source_for_pdf / find_pdf_for_source; list_comments / reply_comment; propose_edit for changes a
person should approve. For bulk file work the git URL from get_project works with this token.
Claims: link_evidence / list_claim_reviews / request_claim_check; only people verify claims.
Projects without a manuscript have no files."""


def instructions() -> str:
    """The summary sent at initialize, with this server's address of the full guide."""
    return INSTRUCTIONS.replace("{resource}", agent_guide.RESOURCE_URI).replace("{url}", agent_guide.url())


class PaperTokenVerifier(TokenVerifier):
    """Bearer token → AccessToken carrying the principal in ``claims``."""

    async def verify_token(self, token: str) -> AccessToken | None:
        # The lookup is a blocking DB call; keep it off the event loop.
        principal = await run_in_threadpool(tokens.principal_for_token, token)
        if principal is None:
            return None
        return AccessToken(
            token=token,
            client_id=str(principal.token_id),
            scopes=list(principal.scopes),
            claims={"user_id": str(principal.user.id), "token_id": str(principal.token_id),
                    "role": principal.user.role, "project_id": principal.project_id},
        )


def current_viewer() -> Viewer:
    access = get_access_token()
    if access is None:
        raise ToolError("Not authenticated: send Authorization: Bearer <token>.")
    claims = access.claims or {}
    return Viewer(user_id=claims.get("user_id"), token_id=claims.get("token_id"),
                  scopes=frozenset(access.scopes or ()), role=claims.get("role", "member"),
                  project_id=claims.get("project_id"))


def _content(result: agent_tools.Result) -> ToolResult:
    blocks = [TextContent(type="text", text=json.dumps(result.data, ensure_ascii=False, default=str))]
    if result.image:
        blocks.append(Image(data=result.image, format="png").to_image_content())
    return ToolResult(content=blocks, structured_content=result.data)


def _mcp_function(spec: agent_tools.Tool):
    """A function with the tool's own parameters (minus conn/viewer) for FastMCP's schema; REST
    validates against the same list (:func:`sqa_papers.access.tools.validate_args`)."""
    params = agent_tools.parameters(spec)

    def run(**kwargs) -> ToolResult:
        try:
            return _content(agent_tools.call(spec.name, current_viewer(), **kwargs))
        except AccessError as exc:
            raise ToolError(f"{exc.code}: {exc.detail}") from exc

    run.__name__ = spec.name
    run.__doc__ = spec.description
    run.__signature__ = inspect.Signature(params, return_annotation=ToolResult)
    run.__annotations__ = {p.name: p.annotation for p in params} | {"return": ToolResult}
    return run


def guide() -> str:
    """The full guide for agents (static text; the HTTP layer already demands a valid token)."""
    return agent_guide.text()


def create_server() -> FastMCP:
    auth = PaperTokenVerifier(base_url=f"{settings.public_base_url}/mcp")
    server = FastMCP("SQA Paper Tool", instructions=instructions(), auth=auth)
    server.resource(agent_guide.RESOURCE_URI, name="agent-guide", title="Guide for agents",
                    mime_type="text/markdown",
                    description="How to use this platform: scopes, rules, every tool, workflows.")(guide)
    for spec in agent_tools.TOOLS.values():
        server.tool(_mcp_function(spec), name=spec.name, description=spec.description,
                    annotations={"readOnlyHint": spec.scope not in ("register", "projects:write")})
    return server


def build_mcp():
    """``(asgi_app, lifespan)`` for :func:`sqa_papers.api.app.create_app` to mount at ``/mcp``."""
    app = create_server().http_app(path="/", stateless_http=True)
    return app, app.lifespan
