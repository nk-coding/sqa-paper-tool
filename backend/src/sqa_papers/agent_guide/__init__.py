"""The guide for external agents: one Markdown file shipped in the package (``guide.md``).

It is the single source of every way an agent finds it: the MCP server's ``instructions`` point to
it, the MCP tool ``get_agent_guide`` and the resource :data:`RESOURCE_URI` return it, and REST serves
it at :data:`REST_PATH` (any agent token, or a signed-in user). ``docs/agents/mcp.md`` includes the
same file instead of copying it (guard: ``tests/test_the_agent_guide_has_one_source.py``).

The text is static: no paper data. ``<base>`` in it stands for the app's address and is filled
with ``PUBLIC_BASE_URL`` (path prefix included) when served, so agents get working URLs.
"""

from __future__ import annotations

from functools import cache
from importlib import resources

from ..config import settings

GUIDE_FILE = "guide.md"
REST_PATH = "/api/v1/agent/guide"
RESOURCE_URI = "sqa://agent-guide"
TOOL_NAME = "get_agent_guide"
PLACEHOLDER = "<base>"


@cache
def source() -> str:
    """The guide as shipped (with the ``<base>`` placeholder), the text the docs page includes."""
    return resources.files(__package__).joinpath(GUIDE_FILE).read_text(encoding="utf-8")


def text(base: str | None = None) -> str:
    """The guide for agents, ``<base>`` replaced by ``base`` (default: ``PUBLIC_BASE_URL``)."""
    return source().replace(PLACEHOLDER, (base if base is not None else settings.public_base_url).rstrip("/"))


def url(base: str | None = None) -> str:
    """The absolute REST address of the guide."""
    return (base if base is not None else settings.public_base_url).rstrip("/") + REST_PATH
