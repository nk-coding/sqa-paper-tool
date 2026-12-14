"""Guard (ADR 2 §10, phase 3): ``search_sources`` searches the head version of every kind with text,
each hit by the selector that cites it — code and note lines ``L<n>``, CSV rows ``row:<n>``, JSON values
``key:<pointer>``, log lines ``L<n>``, web sentences ``s:<n>``, the innermost matching HTML element
``el:<id>`` and an image's vision descriptions (whole or ``rect:…``). The agent tool and the project
chat run the one search (``sources.search``), so the chat finds data and HTML too; every address a hit
names reads back through ``read_source``."""
# ruff: noqa: F811

from db_fixtures import app, temp_db  # noqa: F401
from images_support import LEFT, picture
from sources_support import setup, tool, upload
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db
from sqa_papers.chat import project_tools
from sqa_papers.chat import scope as S
from sqa_papers.chat import sources as registry
from sqa_papers.chat.tools import ToolContext, dispatch
from sqa_papers.sources import model, vision

CSV = "model,f1\nbaseline,0.61\nquokka,0.873\n"
JSON = '{"rq1": {"precision": 0.912, "note": "quokka wins"}, "rq2": [1, 2]}'
LOG = "start\nepoch 3 quokka loss 0.2\ndone\n"
HTML = ("<html><body><section id='results'><h2>Results</h2><p id='best'>The quokka model reached 0.873."
        "</p></section></body></html>")
PAGE = "<html><body><p>Vendors list many models. The quokka model is listed as stable.</p></body></html>"
NOTE = "# Decision\n\nWe keep the quokka model.\n"


def _web_source(s: dict) -> None:
    """A fetched web page as the worker stores it (no network in the test)."""
    with db.connection() as conn:
        row = model.create(conn, s["pid"], kind="web", name="vendor.html", origin="url",
                           created_by=str(s["owner"]["id"]), created_via="user")
        model.add_version(conn, row, PAGE.encode(), created_by=None, created_via="user")


def _image_with_description(s: dict) -> None:
    made = s["member"].post(f"/api/projects/{s['pid']}/sources/upload",
                            files={"file": ("plot.png", picture())}).json()
    vision.store(made["head"]["id"], LEFT, "vlm-test", "A red bar labelled quokka.")


def _project(app, fakes) -> dict:
    s = setup(app, fakes)
    for name, text in (("results.csv", CSV), ("scores.json", JSON), ("train.log", LOG),
                       ("explorer.html", HTML), ("eval.py", "x = 1\nquokka = load()\n")):
        assert upload(s["member"], s["pid"], text, name=name).status_code == 201, name
    assert s["member"].post(f"/api/projects/{s['pid']}/sources/notes",
                            json={"text": NOTE, "name": "Decision"}).status_code == 201
    _web_source(s)
    _image_with_description(s)
    return s


def test_the_agent_tool_finds_every_kind_by_its_selector(app, fakes):
    s = _project(app, fakes)
    found = tool(s["token"], "search_sources", query="QUOKKA")
    assert found.status_code == 200, found.text
    hits = {(h["kind"], h["source"]): h for h in found.json()["hits"]}
    picked = {k: (h["unit"], h["selector"]) for k, h in hits.items()}
    assert picked[("data", "results-csv")] == ("row", "row:2")
    assert picked[("data", "train-log")] == ("line", "L2")
    assert picked[("code", "eval-py")] == ("line", "L2")
    assert picked[("note", "decision")] == ("line", "L3")
    assert picked[("web", "vendor-html")] == ("sentence", "s:2")
    assert picked[("html", "explorer-html")] == ("element", "el:best")  # innermost, not the section
    assert picked[("image", "plot-png")] == ("vision", LEFT)
    assert picked[("data", "scores-json")] == ("value", "key:/rq1/note")
    assert hits[("data", "results-csv")]["snippet"] == "quokka | 0.873"
    assert hits[("data", "scores-json")]["snippet"] == "/rq1/note: quokka wins"
    for h in hits.values():
        assert h["address"].startswith(f"src:{h['source']}@{h['version']}")
        back = tool(s["token"], "read_source", source=h["source"], selector=h["selector"])
        assert back.status_code == 200 and back.json()["address"] == h["address"], h

    pointer = tool(s["token"], "search_sources", query="precision 0.912").json()["hits"]
    assert [(h["selector"], h["snippet"]) for h in pointer] == [("key:/rq1/precision",
                                                                 "/rq1/precision: 0.912")]
    only = tool(s["token"], "search_sources", query="quokka", kind="data", limit=2).json()["hits"]
    assert len(only) == 2 and {h["kind"] for h in only} == {"data"}
    one = tool(s["token"], "search_sources", query="quokka", source="explorer-html").json()["hits"]
    assert [h["selector"] for h in one] == ["el:best"]
    assert tool(s["token"], "search_sources", query="  ").status_code == 422
    assert tool(s["token"], "search_sources", query="x", kind="pdf").status_code == 422


def test_the_project_chat_runs_the_same_search_and_cites_its_hits(app, fakes):
    s = _project(app, fakes)
    ctx = ToolContext(scope=S.Scope("project"), chat_id=None, owner_id=str(s["owner"]["id"]), lang="en",
                      reg=registry.new(), project_id=s["pid"], manuscript=True)
    found = dispatch(ctx, "search_sources", {"query": "quokka 0.873"}, project_tools.tool_names(True))
    assert found.ok, found.text
    assert "#row:2: quokka | 0.873" in found.text
    assert "#el:best: The quokka model reached 0.873." in found.text
    addresses = [x["address"] for x in registry.items(ctx.reg)]
    assert any(a.startswith("src:results-csv@") and a.endswith("#row:2") for a in addresses)
    assert any(a.startswith("src:explorer-html@") and a.endswith("#el:best") for a in addresses)
