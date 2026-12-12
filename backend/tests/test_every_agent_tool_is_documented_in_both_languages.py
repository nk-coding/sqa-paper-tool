"""Guard: every tool of the registry (``access.tools.TOOLS``, served over MCP and REST) is documented
with its scope in the agent guides, in English and German, and the guides name no tool that is gone."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from sqa_papers.access.tools import TOOLS

DOCS = Path(__file__).resolve().parents[2] / "docs"
GUIDES = {"en": DOCS / "agents" / "mcp.md", "de": DOCS / "de" / "agents" / "mcp.md"}
HEADERS = ("| Tool | Scope |", "| Werkzeug | Scope |")


def _rows(text: str) -> dict[str, str]:
    """Tool name → scope from the guide's tool tables (header ``| Tool | Scope | …``, rows
    ``| `a` / `b` | scope | …``) up to the next blank line."""
    out, inside = {}, False
    for line in text.splitlines():
        if line.startswith(HEADERS):
            inside = True
        elif not line.strip():
            inside = False
        elif inside and line.startswith("| `"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            for name in re.findall(r"`([a-z_]+)`", cells[0]):
                out[name] = cells[1] if len(cells) > 1 else ""
    return out


@pytest.mark.parametrize("lang", sorted(GUIDES))
def test_every_tool_is_documented_with_its_scope(lang):
    rows = _rows(GUIDES[lang].read_text())
    missing = sorted(set(TOOLS) - set(rows))
    assert not missing, f"{GUIDES[lang]} does not document {missing}"
    wrong = sorted(n for n, t in TOOLS.items() if rows[n] != t.scope)
    assert not wrong, f"{GUIDES[lang]}: wrong scope for {wrong}"
    gone = sorted(set(rows) - set(TOOLS))
    assert not gone, f"{GUIDES[lang]} documents tools that do not exist: {gone}"
