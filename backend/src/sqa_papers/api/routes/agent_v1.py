"""REST mirror of the MCP tools for scripts: ``/api/v1/agent/*`` with a Bearer agent token.

Every token belongs to one project; the tools work inside it (no project argument).

``GET /v1/agent/tools`` lists tools (name, scope, description); ``POST /v1/agent/tools/{name}``
runs one with a JSON object of arguments. Images come back base64 in ``image_png``;
``GET /v1/agent/figure`` returns a figure as ``image/png`` directly, ``GET /v1/agent/paper.pdf`` the PDF of
a non-confidential project paper. Same caps, budget and
audit as MCP (all of it lives in :mod:`sqa_papers.access.tools`).

``GET /v1/agent/guide`` serves the guide for agents (:mod:`sqa_papers.agent_guide`, Markdown as
``text/plain`` so a browser shows it too) to any agent token or signed-in user; the tool listing
names its URL.
"""

from __future__ import annotations

import base64
from typing import Any

from fastapi import APIRouter, Body, Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse, Response

from ... import agent_guide
from ...access import tools as agent_tools
from ...access.common import AccessError, Viewer
from ..deps import Principal, agent_or_user, agent_principal, require_scope
from ..errors import api_error

router = APIRouter(prefix="/v1/agent", tags=["agent"])
_read_scope = require_scope("read")


def _run(principal: Principal, name: str, args: dict[str, Any]) -> agent_tools.Result:
    try:
        return agent_tools.call(name, Viewer.of(principal), **args)
    except AccessError as exc:
        raise api_error(exc.status, exc.detail, exc.code) from exc
    except TypeError as exc:  # wrong/missing arguments
        raise api_error(422, f"bad arguments for {name}: {exc}", "invalid") from exc


@router.get("/tools")
def list_tools(principal: Principal = Depends(agent_principal)) -> dict:
    return {"guide": agent_guide.url(), "tools": [
        {"name": t.name, "scope": t.scope, "description": t.description,
         "allowed": agent_tools.scope_allows(principal.scopes, t.scope)}
        for t in agent_tools.TOOLS.values()
    ]}


@router.get("/guide", response_class=PlainTextResponse)
def guide(_who=Depends(agent_or_user)) -> PlainTextResponse:
    """The guide for agents (static Markdown, no paper data): any agent token or a signed-in user."""
    return PlainTextResponse(agent_guide.text(), headers={"Cache-Control": "no-cache"})


@router.post("/tools/{name}")
async def run_tool(name: str, args: dict[str, Any] = Body(default_factory=dict),
                   principal: Principal = Depends(agent_principal)) -> dict:
    result = await run_in_threadpool(_run, principal, name, args)
    body = dict(result.data)
    if result.image:
        body["image_png"] = agent_tools.image_b64(result)
    return body


@router.get("/figure")
async def figure_png(paper: str, figure: str, principal: Principal = Depends(_read_scope)) -> Response:
    result = await run_in_threadpool(_run, principal, "get_figure", {"paper": paper, "figure": figure})
    return Response(result.image or b"", media_type="image/png")


@router.get("/paper.pdf")
async def paper_pdf(paper: str, principal: Principal = Depends(_read_scope)) -> Response:
    """The PDF of a non-confidential project paper (tool ``get_paper_pdf``; same rules and audit)."""
    result = await run_in_threadpool(_run, principal, "get_paper_pdf", {"paper": paper})
    return Response(base64.b64decode(result.data["pdf_base64"]), media_type="application/pdf")


@router.get("/ping")
def ping(principal: Principal = Depends(agent_principal)) -> dict:
    return {"ok": True, "user": principal.user.username, "scopes": list(principal.scopes),
            "project_id": principal.project_id, "guide": agent_guide.url()}
