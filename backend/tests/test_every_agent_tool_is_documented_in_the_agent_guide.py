"""Guard: every tool of the registry (``access.tools.TOOLS``, served over MCP and REST) is documented
with its scope and every argument in the agent guide, and the guide names no tool that is gone (a 422
for a wrong argument also lists the accepted ones, ``access.tools.accepted``). The guide is the file
shipped in the package (``sqa_papers/agent_guide/guide.md``), which agents get from the server and
docs/agents/mcp.md includes (test_the_agent_guide_has_one_source.py)."""

from __future__ import annotations

import re
from pathlib import Path

from sqa_papers import agent_guide
from sqa_papers.access.common import AccessError
from sqa_papers.access.tools import TOOLS, accepted, parameters, validate_args

GUIDE = Path(agent_guide.__file__).with_name(agent_guide.GUIDE_FILE)
HEADERS = ("| Tool | Scope |",)


def _rows(text: str, cell: int = 1) -> dict[str, str]:
    """Tool name → scope (``cell`` 1; 2: the arguments) from the guide's tool tables (header ``| Tool |
    Scope | …``, rows ``| `a` / `b` | scope | …``) up to the next blank line."""
    out, inside = {}, False
    for line in text.splitlines():
        if line.startswith(HEADERS):
            inside = True
        elif not line.strip():
            inside = False
        elif inside and line.startswith("| `"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            for name in re.findall(r"`([a-z_]+)`", cells[0]):
                out[name] = cells[cell] if len(cells) > cell else ""
    return out


def test_every_tool_is_documented_with_its_scope():
    rows = _rows(GUIDE.read_text())
    missing = sorted(set(TOOLS) - set(rows))
    assert not missing, f"{GUIDE} does not document {missing}"
    wrong = sorted(n for n, t in TOOLS.items() if rows[n] != t.scope)
    assert not wrong, f"{GUIDE}: wrong scope for {wrong}"
    gone = sorted(set(rows) - set(TOOLS))
    assert not gone, f"{GUIDE} documents tools that do not exist: {gone}"


def test_every_tool_argument_is_named_in_the_guide_and_in_a_422():
    args = _rows(GUIDE.read_text(), cell=2)
    missing = {n: [p.name for p in parameters(t) if f"`{p.name}`" not in args.get(n, "")]
               for n, t in TOOLS.items()}
    missing = {n: m for n, m in missing.items() if m}
    assert not missing, f"{GUIDE} does not name these arguments: {missing}"
    try:
        validate_args("request_claim_check", {"claim": "x"})
    except AccessError as exc:
        assert "claim: Unexpected keyword argument" in exc.detail
        assert exc.detail.endswith(f"Accepted arguments: {accepted('request_claim_check')}")
        assert "claims: " in exc.detail
    else:
        raise AssertionError("an unknown argument must be refused")
