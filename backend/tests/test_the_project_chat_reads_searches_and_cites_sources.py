"""Guard (ADR 2, decision 2026-12-14 "the project chat reads and cites sources like papers"): the chat
lists, searches and reads its project's sources, confidential ones included (it is internal), and every
span it returns gets a ``[Source n]`` number under its ``src:`` address; ``attach_evidence`` links such
a span to a claim (``created_via``/``added_via`` agent) and registers it too."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from sources_support import CODE, SENTENCE, claim, setup, upload
from writing_fakes import fakes  # noqa: F401

from sqa_papers.chat import project_tools, source_tools
from sqa_papers.chat import scope as S
from sqa_papers.chat import sources as registry
from sqa_papers.chat.tools import ToolContext, dispatch


def _ctx(s) -> ToolContext:
    return ToolContext(scope=S.Scope("project"), chat_id=None, owner_id=str(s["owner"]["id"]), lang="en",
                       reg=registry.new(), project_id=s["pid"], manuscript=True)


def test_the_chat_lists_searches_reads_and_cites_sources(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CODE)
    s["member"].patch(f"/api/projects/{s['pid']}/sources/eval-py", json={"confidential": True})
    ctx = _ctx(s)
    assert set(source_tools.SOURCE_TOOLS) <= set(project_tools.tool_names(False))

    listed = dispatch(ctx, "list_sources", {}, project_tools.tool_names(True))
    assert listed.ok and "eval-py" in listed.text and "confidential" in listed.text
    found = dispatch(ctx, "search_sources", {"query": "LINE 5"}, project_tools.tool_names(True))
    assert found.ok and "#L5: line 5 of" in found.text and "line 4" not in found.text
    read = dispatch(ctx, "read_source", {"source": "eval-py", "selector": "L2-L3"},
                    project_tools.tool_names(True))
    assert read.ok and "    2| line 2 of" in read.text
    addresses = [x["address"] for x in registry.items(ctx.reg)]
    assert any(a.startswith("src:eval-py@") and a.endswith("#L5") for a in addresses)
    assert any(a.endswith("#L2-L3") for a in addresses)


def test_the_chat_links_a_source_span_to_a_claim(app, fakes):
    s = setup(app, fakes)
    upload(s["member"], s["pid"], CODE)
    ctx = _ctx(s)
    linked = dispatch(ctx, "attach_evidence", {"path": "main.tex", "quote": SENTENCE, "paper": "src:eval-py",
                                               "item_key": "L4"}, project_tools.tool_names(True))
    assert linked.ok, linked.text
    claim_id = linked.text.split("claim ")[1].split(" ")[0]
    (item,) = claim(s["member"], s, claim_id)["evidence"]
    assert item["address"].endswith("#L4") and item["added_via"] == "agent"
    assert any(x["address"] == item["address"] for x in registry.items(ctx.reg))
