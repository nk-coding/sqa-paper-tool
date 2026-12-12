"""Guard for the agent-parity rule (CLAUDE.md, docs/develop/agent-parity.md): every project route is a
row of ``access.agent_parity.ROWS``; agent-capable rows name registered tools or token-open routes;
excluded rows are closed to tokens (or name the guard that proves the refusal); every registered tool
has a row; the docs show exactly the generated matrix."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from sqa_papers.access import agent_parity as AP
from sqa_papers.access.tools import TOOLS
from sqa_papers.api.app import api_routes, create_app
from sqa_papers.auth.deps import agent_principal

ROOT = Path(__file__).resolve().parents[2]
STATUSES = {AP.TOOL, AP.API, AP.GIT, AP.NO, AP.WIP}


def _gates(dependant) -> list:
    found = []
    for dep in dependant.dependencies:
        if getattr(dep.call, "__auth_gate__", False):
            found.append(dep.call)
        found.extend(_gates(dep))
    return found


def _token_open(route) -> bool:
    """A project token passes the route's gate (project_viewer with tokens_ok, or an agent gate)."""
    for gate in _gates(route.dependant):
        if getattr(gate, "__tokens_ok__", False) or gate is agent_principal \
                or gate.__name__.startswith("require_scope_"):
            return True
    return False


@pytest.fixture(scope="module")
def project_routes() -> dict[tuple[str, str], bool]:
    """(method, path) → open to project tokens, for every route below /api/projects/{project_id}."""
    out = {}
    for route in api_routes(create_app(with_mcp=False)):
        if route.path == AP.PROJECT or route.path.startswith(AP.PROJECT + "/"):
            for method in sorted(getattr(route, "methods", None) or {"WS"}):
                out[(method, route.path)] = _token_open(route)
    assert len(out) > 50, "route discovery found (almost) nothing"
    return out


def _listed() -> set[tuple[str, str]]:
    return {r for row in AP.ROWS for r in row.full_routes()}


def test_every_project_route_is_a_row_of_the_parity_table(project_routes):
    missing = sorted(set(project_routes) - _listed())
    assert not missing, ("project routes missing from access/agent_parity.py (add a row: tool, api, git, "
                         f"no with a reason, or in_progress with an owner): {missing}")


def test_rows_name_only_routes_that_exist(project_routes):
    stale = sorted(_listed() - set(project_routes))
    assert not stale, f"rows name routes that do not exist: {stale}"


def test_rows_are_complete_and_keys_unique():
    keys = [row.key for row in AP.ROWS]
    assert len(keys) == len(set(keys))
    for row in AP.ROWS:
        assert row.status in STATUSES, row.key
        assert row.ui and row.ui_de and row.why and row.why_de, f"{row.key}: text in both languages"
        if row.status == AP.WIP:
            assert row.owner, f"{row.key}: in_progress rows name the stream building it"
        if row.status in (AP.API, AP.GIT):
            assert row.scope, f"{row.key}: name the token scope"


def test_tool_rows_name_registered_tools_and_every_tool_has_a_row():
    for row in AP.ROWS:
        if row.status == AP.TOOL:
            assert row.tools, f"{row.key}: a tool row names its tools"
        if row.status != AP.WIP:
            unknown = [t for t in row.tools if t not in TOOLS]
            assert not unknown, f"{row.key}: unregistered tools {unknown}"
    mapped = {t for row in AP.ROWS if row.status in (AP.TOOL, AP.WIP) for t in row.tools}
    assert not sorted(set(TOOLS) - mapped), f"tools without a parity row: {sorted(set(TOOLS) - mapped)}"


def test_api_rows_are_open_to_tokens(project_routes):
    for row in AP.ROWS:
        if row.status == AP.API:
            closed = [r for r in row.full_routes() if not project_routes.get(r)]
            assert not closed, f"{row.key}: marked REST-only but closed to tokens: {closed}"


def _guard_exists(spec: str) -> bool:
    name, _, test = spec.partition("::")
    hits = list((ROOT / "backend" / "tests").glob(name))
    return len(hits) == 1 and re.search(rf"^def {re.escape(test)}\(", hits[0].read_text(), re.M) is not None


def test_excluded_routes_are_closed_to_tokens_or_name_their_guard(project_routes):
    for row in AP.ROWS:
        if row.status != AP.NO:
            continue
        open_ = [r for r in row.full_routes() if project_routes.get(r)]
        if open_:
            assert row.guard, f"{row.key}: excluded but open to tokens {open_}; close it or name a guard test"
        if row.guard:
            assert _guard_exists(row.guard), f"{row.key}: guard {row.guard} not found"


@pytest.mark.parametrize("lang", sorted(AP.DOCS))
def test_the_docs_show_the_generated_matrix(lang):
    doc = (ROOT / AP.DOCS[lang]).read_text()
    assert AP.BEGIN in doc and AP.END in doc, f"{AP.DOCS[lang]} lacks the parity markers"
    assert AP.splice(doc, AP.render(lang)) == doc, (
        f"{AP.DOCS[lang]} is out of date: run `uv run python -m sqa_papers.access.agent_parity`")
