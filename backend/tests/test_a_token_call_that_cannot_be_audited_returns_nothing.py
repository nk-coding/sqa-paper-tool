"""Guard (ADR 3 §8, docs/develop/agent-api.md "Audit"): the budget for confidential papers, the upload
allowance and the verify rate are all counted from ``audit_log``, so a token call whose audit row
cannot be written must return nothing. ``detail`` is sanitised (NUL, lone surrogates) and capped, so
arguments cannot make the row fail; refusals (unknown tool, missing scope, bad arguments) are audited
too; REST validates tool arguments against the tool's signature like MCP."""
# ruff: noqa: F811

import asyncio
import json
from contextlib import contextmanager
from urllib.parse import quote

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper, project_of

from sqa_papers import db
from sqa_papers.access import audit
from sqa_papers.config import settings

BAD = {"NUL": "\u0000", "lone surrogate": "\ud800"}


def _tool(client, name, **args):
    """JSON with ASCII escapes, so lone surrogates reach the server as JSON allows them."""
    return client.post(f"/api/v1/agent/tools/{quote(name)}", content=json.dumps(args),
                       headers={"Content-Type": "application/json"})


def _rows(token_id: str) -> list[dict]:
    with db.connection() as conn:
        return conn.execute("SELECT tool, status, chars_returned, item_key, detail, "
                            "length(detail::text) AS size FROM audit_log WHERE token_id = %s ORDER BY id",
                            (token_id,)).fetchall()


def _setup(app, scopes=("read",)):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    agent, created = agent_client(app, owner, scopes=scopes, project_id=pid)
    return pid, agent, created["token"]["id"]


@pytest.mark.parametrize("bad", list(BAD.values()), ids=list(BAD))
def test_a_bad_character_in_an_argument_does_not_switch_the_budget_off(app, bad):
    pid, agent, token_id = _setup(app)
    secret = held_paper(pid, confidential=True, sentences=400, sentence_len=200)  # 80 000 chars
    got, refused = 0, None
    for i in range(5, 400, 10):
        resp = _tool(agent, "get_passage", paper=secret["ref"], item=f"{bad}#s:{i}", around=5)
        if resp.status_code != 200:
            refused = resp
            break
        got += sum(len(s["text"]) for s in resp.json()["sentences"])
    assert refused is not None and refused.json()["code"] == "budget_exhausted", "paging never stopped"
    assert got <= settings.external_budget_chars_per_paper
    rows = [r for r in _rows(token_id) if r["tool"] == "get_passage"]
    assert sum(r["chars_returned"] for r in rows) == got
    stored = json.dumps([r["detail"] for r in rows]) + "".join(r["item_key"] or "" for r in rows)
    assert "\\u0000" not in stored and "\\ud800" not in stored


@contextmanager
def audit_rows_refused(condition: str):
    """A trigger that makes the ``audit_log`` insert fail for rows matching ``condition``."""
    with db.connection() as conn:
        conn.execute("CREATE FUNCTION refuse_audit() RETURNS trigger LANGUAGE plpgsql AS "
                     "$$ BEGIN RAISE EXCEPTION 'audit refused'; END $$")
        conn.execute("CREATE TRIGGER refuse_audit BEFORE INSERT ON audit_log FOR EACH ROW "
                     f"WHEN ({condition}) EXECUTE FUNCTION refuse_audit()")
    try:
        yield
    finally:
        with db.connection() as conn:
            conn.execute("DROP TRIGGER refuse_audit ON audit_log")
            conn.execute("DROP FUNCTION refuse_audit()")


def test_a_call_whose_audit_row_fails_returns_nothing(app):
    pid, agent, token_id = _setup(app)
    secret = held_paper(pid, confidential=True, sentences=20, sentence_len=200)
    with audit_rows_refused("NEW.tool = 'get_passage'"):
        resp = _tool(agent, "get_passage", paper=secret["ref"], item="s:5", around=5)
    assert resp.status_code == 500 and resp.json()["code"] == "audit_failed", resp.text
    assert "Attention sentence" not in resp.text
    assert _rows(token_id) == []
    assert _tool(agent, "get_passage", paper=secret["ref"], item="s:5", around=5).status_code == 200


def test_a_project_route_whose_audit_row_fails_does_nothing(app):
    pid, agent, token_id = _setup(app, scopes=("projects:read",))
    with audit_rows_refused("NEW.tool LIKE 'project:%'"):
        resp = agent.get(f"/api/projects/{pid}")
    assert resp.status_code == 500 and resp.json()["code"] == "audit_failed", resp.text
    assert _rows(token_id) == []


def test_scope_refusals_and_unknown_tools_leave_an_audit_row(app):
    _pid, agent, token_id = _setup(app)
    assert _tool(agent, "write_project_file", path="x.tex", content="x").status_code == 403
    assert _tool(agent, "no_such_tool\u0000", x="\ud800").status_code == 404
    rows = {r["tool"]: r for r in _rows(token_id)}
    assert rows["write_project_file"]["status"] == "forbidden"
    assert rows["no_such_tool"]["status"] == "unknown_tool"
    assert rows["write_project_file"]["detail"]["args"]["path"] == "x.tex"


def test_a_huge_nested_argument_is_stored_capped(app):
    _pid, agent, token_id = _setup(app)
    deep: object = "\u0000end"
    for _ in range(60):
        deep = {"k\u0000": [deep, "A" * 5000]}
    resp = _tool(agent, "find_paper", query="x" * 100_000, junk=["A" * 1000] * 2000, deep=deep)
    assert resp.status_code == 422, resp.text
    (row,) = _rows(token_id)
    assert row["status"] == "invalid" and row["size"] <= audit.MAX_DETAIL_CHARS + 50
    assert row["detail"].get("cut") is True


def test_the_sanitiser_keeps_small_values_and_caps_everything_else():
    clean = audit.clean_detail({"a": "x\u0000y\ud800", "n": 3, "f": float("nan"), "l": list(range(100)),
                                "d": {"e": {"f": {"g": {"h": {"i": {"j": 1}}}}}}})
    assert clean["a"] == "xy\ufffd" and clean["n"] == 3 and clean["f"] == "nan"
    assert len(clean["l"]) <= audit.MAX_LIST + 1
    assert "\\u0000" not in json.dumps(clean)
    assert audit.clean_text("tool\u0000\ud800" + "x" * 1000, 50) == "tool\ufffd" + "x" * 45


BAD_ARGS = {
    "unknown argument": {"paper": "x", "item": "s:1", "junk": 1},
    "object for a string": {"paper": {"a": 1}, "item": "s:1"},
    "word for a number": {"paper": "x", "item": "s:1", "around": "many"},
    "missing argument": {"item": "s:1"},
    "argument named like call's own": {"paper": "x", "item": "s:1", "viewer": "admin"},
}


@pytest.mark.parametrize("args", list(BAD_ARGS.values()), ids=list(BAD_ARGS))
def test_rest_refuses_bad_arguments_with_422_like_mcp(app, args):
    _pid, agent, token_id = _setup(app)
    resp = _tool(agent, "get_passage", **args)
    assert resp.status_code == 422 and resp.json()["code"] == "invalid", resp.text
    assert [r["status"] for r in _rows(token_id)] == ["invalid"]
    fastmcp = pytest.importorskip("fastmcp")
    from sqa_papers.mcp_server import create_server

    async def over_mcp():
        async with fastmcp.Client(create_server()) as client:
            return await client.call_tool("get_passage", args, raise_on_error=False)

    result = asyncio.run(over_mcp())
    assert result.is_error and "Not authenticated" not in str(result.content)
