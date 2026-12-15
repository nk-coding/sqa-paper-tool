"""Guard (docs/develop/ingest.md, "A partial analysis"): a paper analysed without GROBID is ``ready`` (worth
having) but lacks its section structure, parsed references and in-text citations, and says so wherever it
is shown: ``missing_layers`` on the project's paper rows and the reader's structure, ``missing_layers``
and a ``note`` in the agent tools (``list_references`` too, instead of a bare empty list;
``list_project_papers`` carries ``missing_layers``). It is derived
from the sources the analysis recorded, so papers analysed before the rule count, and a re-analysis with
GROBID clears it. ``sqa-papers reanalyse --partial`` finds exactly these papers (SQL twin of the rule)."""
# ruff: noqa: F811

import argparse

from db_fixtures import app, ready_paper, temp_db  # noqa: F401
from psycopg.types.json import Jsonb
from reanalysis_support import analysis, reanalyse
from reorg_agents_support import hold, project_of, signed_in, token_for

from sqa_papers import cli, db
from sqa_papers.ingest import gaps, reanalysis

UNREACHABLE = {"sources": ["pdfium", "docling"],
               "warnings": ["grobid: unreachable: GROBID not reachable at http://paper-grobid:8070"]}
COMPLETE = {"sources": ["pdfium", "grobid", "docling"], "warnings": []}


def _ingested(paper: dict, ingest: dict | None) -> dict:
    with db.connection() as conn:
        conn.execute("UPDATE papers SET metadata = %s WHERE id = %s",
                     (Jsonb({"ingest": ingest} if ingest is not None else {}), paper["id"]))
    return {**paper, "metadata": {"ingest": ingest}}


def test_only_a_ready_analysis_whose_sources_lack_grobid_misses_layers():
    def paper(state, ingest):
        return {"state": state, "metadata": {"ingest": ingest} if ingest is not None else None}

    assert gaps.missing_layers(paper("ready", UNREACHABLE)) == ["sections", "references", "citations"]
    assert gaps.missing_layers(paper("ready", {"sources": ["pdfium"], "reused": True})) != []
    for complete in (paper("ready", COMPLETE), paper("ready", None), paper("ready", {"warnings": []}),
                     paper("processing", UNREACHABLE), paper("failed", UNREACHABLE)):
        assert gaps.missing_layers(complete) == [] and gaps.note(complete) is None
    assert "GROBID was unreachable" in gaps.note(paper("ready", UNREACHABLE))
    old_style = {"sources": ["pdfium"], "warnings": ["grobid: GROBID not reachable at http://x: refused"]}
    assert "GROBID was unreachable" in gaps.note(paper("ready", old_style))
    failed = {"sources": ["pdfium"], "warnings": ["grobid: failed: GROBID failed with 500: pdfalto"]}
    assert "could not read the PDF" in gaps.note(paper("ready", failed))


def test_the_project_and_the_reader_show_the_gap(app):
    client, _user = signed_in(app)
    project = project_of(client)
    partial, complete = ready_paper(), ready_paper()
    _ingested(partial, UNREACHABLE)
    _ingested(complete, COMPLETE)
    for p in (partial, complete):
        hold(project, p["id"])
    rows = {r["id"]: r for r in client.get(f"/api/projects/{project}/papers").json()}
    assert rows[str(partial["id"])]["missing_layers"] == ["sections", "references", "citations"]
    assert rows[str(complete["id"])]["missing_layers"] == []
    one = client.get(f"/api/projects/{project}/papers/{partial['id']}").json()
    assert one["missing_layers"] == ["sections", "references", "citations"]
    structure = client.get(f"/api/projects/{project}/papers/{partial['id']}/structure").json()
    assert structure["missing_layers"] == ["sections", "references", "citations"]


def _tool(token, name: str, **args) -> dict:
    resp = token.post(f"/api/v1/agent/tools/{name}", json=args)
    assert resp.status_code == 200, (name, resp.text)
    return resp.json()


def test_agents_are_told_what_a_partial_paper_lacks_and_why(app):
    client, _user = signed_in(app)
    project = project_of(client)
    partial, complete = ready_paper(), ready_paper()
    _ingested(partial, UNREACHABLE)
    _ingested(complete, COMPLETE)
    for p in (partial, complete):
        hold(project, p["id"])
    token, _ = token_for(app, client, project)
    for name in ("paper_status", "paper_overview", "list_references"):
        told = _tool(token, name, paper=partial["ref"])
        assert told["missing_layers"] == ["sections", "references", "citations"], name
        assert "GROBID was unreachable" in told["note"] and "re-analyse" in told["note"], name
        whole = _tool(token, name, paper=complete["ref"])
        assert "missing_layers" not in whole and "note" not in whole, name
    found = _tool(token, "find_paper", query=partial["ref"])["papers"]
    assert found[0]["missing_layers"] == ["sections", "references", "citations"]
    listed = {p["paper_id"]: p for p in _tool(token, "list_project_papers")["papers"]}
    assert listed[str(partial["id"])]["missing_layers"] == ["sections", "references", "citations"]
    assert listed[str(complete["id"])]["missing_layers"] == []


def _queued(file_id) -> int:
    with db.connection() as conn:
        return conn.execute("SELECT count(*) AS n FROM jobs WHERE payload->>'reanalysis' = 'true' "
                            "AND payload->>'file_id' = %s", (str(file_id),)).fetchone()["n"]


def test_reanalyse_partial_finds_exactly_the_partial_papers_and_a_grobid_run_clears_them(temp_db, monkeypatch,
                                                                                       capsys):
    shapes = (UNREACHABLE, COMPLETE, None, {"sources": ["pdfium"]})
    papers = [_ingested(ready_paper(sentences=2), ingest) for ingest in shapes]
    mine = {str(p["id"]) for p in papers}
    with db.connection() as conn:  # papers of other tests may be partial too: only these count here
        found = {str(r["id"]) for r in reanalysis.partial(conn)} & mine
        rows = [conn.execute("SELECT * FROM papers WHERE id = %s", (p["id"],)).fetchone() for p in papers]
    assert found == {str(r["id"]) for r in rows if gaps.missing_layers(r)} == {str(papers[0]["id"]),
                                                                              str(papers[3]["id"])}

    args = dict(paper=None, wait=False, partial=True)
    assert cli.cmd_reanalyse(argparse.Namespace(**args, dry_run=True)) == 0
    listed = capsys.readouterr().out
    assert all((str(p["id"]) in listed) == (str(p["id"]) in found) for p in papers)
    assert [_queued(p["current_file_id"]) for p in papers] == [0, 0, 0, 0]
    assert cli.cmd_reanalyse(argparse.Namespace(**args, dry_run=False)) == 0
    assert [_queued(p["current_file_id"]) for p in papers] == [1, 0, 0, 1]
    assert cli.cmd_reanalyse(argparse.Namespace(paper=None, wait=False, partial=False, dry_run=False)) == 2

    repaired = analysis(["One sentence.", "Another sentence."], references=2)
    repaired.sources = ["pdfium", "grobid"]
    reanalyse(monkeypatch, papers[0]["current_file_id"], repaired)
    with db.connection() as conn:
        assert str(papers[0]["id"]) not in {str(r["id"]) for r in reanalysis.partial(conn)}
