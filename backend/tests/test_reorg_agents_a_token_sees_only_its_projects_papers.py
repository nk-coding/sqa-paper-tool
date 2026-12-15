"""Guard (REORG §1/§3, decision 2026-12-11): an agent token belongs to one project and sees only that
project's papers — not the papers of the user's other projects; a paper its project holds
confidentially it reaches only in capped excerpts, even when another project holds the same paper
openly (and that project's token may read it whole). Project tools take no
project argument, REST project routes of other projects answer 404, and every call is audited with
the token's project."""
# ruff: noqa: F811

from db_fixtures import app, clone_paper, temp_db  # noqa: F401
from reorg_agents_support import held_paper, hold, project_of, signed_in, token_for

from sqa_papers import db


def _setup(app):
    client, user = signed_in(app)
    mine, other = project_of(client, "Mine"), project_of(client, "Other")
    token, created = token_for(app, client, mine, scopes=("read", "verify", "projects:read"))
    return client, user, mine, other, token, created


def _tool(token, name: str, **args):
    return token.post(f"/api/v1/agent/tools/{name}", json=args)


def test_paper_tools_see_only_the_tokens_project(app):
    _client, _user, mine, other, token, _ = _setup(app)
    own = held_paper(mine)
    foreign = held_paper(other)  # the same user may read it in the browser, the token may not
    assert _tool(token, "paper_overview", paper=own["ref"]).status_code == 200
    for name, args in (("paper_overview", {}), ("search_paper", {"query": "Attention"}),
                       ("get_passage", {"item": "s:1"}), ("verify_claim", {"claim": "Attention sentence 1"})):
        resp = _tool(token, name, paper=foreign["ref"], **args)
        assert resp.status_code == 404, (name, resp.text)
    found = _tool(token, "find_paper", query=foreign["ref"]).json()["papers"]
    assert found == []
    hits = _tool(token, "search_papers", query="Attention sentence").json()["sentences"]
    assert hits and {h["paper"] for h in hits} == {own["ref"]}
    assert all(f"/p/{mine}/related/" in h["link"] for h in hits)


def test_a_paper_confidential_in_the_tokens_project_stays_capped_even_if_open_elsewhere(app):
    client, _user, mine, other, token, _ = _setup(app)
    paper = held_paper(other)  # openly held by the other project …
    hold(mine, clone_paper(paper["id"], mine)["id"], confidential=True)  # … its own row confidential here
    for name, args in (("paper_overview", {}), ("paper_status", {}), ("list_figures", {})):
        assert _tool(token, name, paper=paper["ref"], **args).status_code == 200, name
    found = _tool(token, "find_paper", query=paper["ref"]).json()["papers"]
    assert [p["ref"] for p in found] == [paper["ref"]]
    refused = _tool(token, "get_paper_text", paper=paper["ref"])
    assert refused.status_code == 403 and refused.json()["code"] == "confidential"
    section = _tool(token, "get_passage", paper=paper["ref"], item="sec:1").json()
    assert section["truncated"] and len(section["sentences"]) <= 10
    other_token, _ = token_for(app, client, other)
    assert _tool(other_token, "get_paper_text", paper=paper["ref"]).status_code == 200


def test_project_tools_take_no_project_and_other_projects_are_unreachable(app):
    _client, _user, mine, other, token, created = _setup(app)
    info = _tool(token, "get_project")
    assert info.status_code == 200, info.text
    assert info.json()["project_id"] == mine and info.json()["manuscript"] is True
    files = _tool(token, "list_project_files")
    assert files.status_code == 200 and any(f["path"] == "main.tex" for f in files.json()["files"])
    assert _tool(token, "list_project_files", project=other).status_code == 422  # no such argument
    assert token.get(f"/api/projects/{mine}/files").status_code == 200
    assert token.get(f"/api/projects/{other}/files").status_code == 404
    with db.connection() as conn:
        rows = conn.execute("SELECT DISTINCT project_id FROM audit_log WHERE token_id = %s AND tool NOT LIKE "
                            "'project:%%'", (created["token"]["id"],)).fetchall()
    assert {str(r["project_id"]) for r in rows} == {mine}


def test_related_work_only_projects_have_no_file_tools(app):
    client, _user = signed_in(app)
    pid = project_of(client, "Survey only", manuscript=False)
    token, _ = token_for(app, client, pid, scopes=("read", "projects:read"))
    assert _tool(token, "get_project").json()["manuscript"] is False
    resp = _tool(token, "list_project_files")
    assert resp.status_code == 409 and resp.json()["code"] == "no_manuscript"


def test_no_tool_takes_a_project_or_collection():
    import inspect

    from sqa_papers.access.tools import TOOLS

    for spec in TOOLS.values():
        params = set(inspect.signature(spec.fn).parameters)
        assert not params & {"project", "collection"}, spec.name
    assert "list_projects" not in TOOLS and "search_collection" not in TOOLS


def test_register_paper_adds_a_project_paper_and_finds_a_confidential_one_already_there(app):
    import uuid

    client, _ = signed_in(app)
    pid = project_of(client, "Register")
    token, _ = token_for(app, client, pid, scopes=("read", "register"))
    doi = f"10.5555/agents.{uuid.uuid4().hex[:8]}"
    resp = _tool(token, "register_paper", identifier=doi)
    assert resp.status_code == 200, resp.text
    assert resp.json()["created"] is True and f"/p/{pid}/related/" in resp.json()["link"]
    with db.connection() as conn:
        row = conn.execute("SELECT source FROM project_papers WHERE project_id = %s AND paper_id = %s",
                           (pid, resp.json()["paper_id"])).fetchone()
    assert row["source"] == "agent"
    assert _tool(token, "register_paper", identifier=doi).json()["created"] is False
    secret = held_paper(pid, confidential=True)
    again = _tool(token, "register_paper", identifier=secret["ref"])
    assert again.status_code == 200 and again.json()["created"] is False
