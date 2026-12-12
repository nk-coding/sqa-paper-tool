"""Guard: MCP tools are generated from the shared registry, so MCP and REST never drift."""

import asyncio

import pytest

from sqa_papers.access.tools import TOOLS, item_key

fastmcp = pytest.importorskip("fastmcp")


def test_every_registered_tool_is_served_over_mcp_with_its_parameters():
    from sqa_papers.mcp_server import create_server

    served = {t.name: t for t in asyncio.run(create_server().list_tools())}
    assert set(served) == set(TOOLS)
    assert set((served["get_figure"].parameters or {}).get("properties", {})) == {"paper", "figure"}


def test_item_numbers_are_normalised_to_keys():
    assert item_key("figure", "3") == "fig:3"
    assert item_key("figure", "Figure 3a") == "fig:3a"
    assert item_key("table", "tab:2") == "tab:2"
    assert item_key("reference", 12) == "ref:12"
