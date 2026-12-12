"""Guard: the guide for agents exists once. The server hands agents the file shipped in the package
(``sqa_papers/agent_guide/guide.md``, inside the backend image's build context), and the docs page
``docs/agents/mcp.md`` includes that same file instead of a copy, so the two cannot drift."""

from __future__ import annotations

import re
from pathlib import Path

from sqa_papers import agent_guide

ROOT = Path(__file__).resolve().parents[2]
PACKAGED = Path(agent_guide.__file__).with_name(agent_guide.GUIDE_FILE)
DOCS_PAGE = ROOT / "docs" / "agents" / "mcp.md"
INCLUDE = re.compile(r"<!--\s*@include:\s*(.*?)\s*-->")  # VitePress' own include syntax
TOOL_TABLE = "| Tool | Scope |"


def test_the_docs_page_includes_the_packaged_guide():
    page = DOCS_PAGE.read_text()
    targets = [(DOCS_PAGE.parent / m).resolve() for m in INCLUDE.findall(page)]
    assert PACKAGED.resolve() in targets, f"{DOCS_PAGE} must include {PACKAGED.relative_to(ROOT)}"
    assert TOOL_TABLE not in page, f"{DOCS_PAGE} copies tool tables; they live in the packaged guide"


def test_no_other_docs_page_copies_the_tool_reference():
    pages = [p for p in (ROOT / "docs").rglob("*.md") if "node_modules" not in p.parts]
    copies = [p.relative_to(ROOT) for p in pages if TOOL_TABLE in p.read_text()]
    assert not copies, f"tool tables belong in the packaged guide only: {copies}"


def test_the_guide_ships_inside_the_package_and_is_served_from_there():
    backend = ROOT / "backend"
    assert PACKAGED.is_relative_to(backend / "src" / "sqa_papers"), "outside the wheel and the image"
    ignored = (backend / ".dockerignore").read_text().splitlines()
    assert not any(line.strip() in ("*.md", "**/*.md") for line in ignored), "the image would drop it"
    assert agent_guide.source() == PACKAGED.read_text(encoding="utf-8")
    assert agent_guide.source().startswith("# "), "the guide starts with its title"


def test_placeholders_stay_in_code_so_the_docs_page_renders_them():
    """VitePress reads a bare ``<base>`` as an HTML tag; inside code it is shown as written."""
    prose = re.sub(r"```.*?```", "", agent_guide.source(), flags=re.S)
    prose = re.sub(r"``.*?``|`[^`]*`", "", prose)
    assert not re.findall(r"<[a-z][^>]*>", prose)


def test_served_copies_carry_this_servers_address():
    served = agent_guide.text("https://papers.example.org/paper/")
    assert agent_guide.PLACEHOLDER not in served
    assert "https://papers.example.org/paper/api/v1/agent/guide" in served
    assert "https://papers.example.org/paper/mcp" in served
    assert agent_guide.url("https://papers.example.org/paper") == "https://papers.example.org/paper" \
        + agent_guide.REST_PATH
