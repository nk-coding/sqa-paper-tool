"""Guard for the rule of 2026-12-18 (CLAUDE.md invariants, docs/develop/ingest.md "The confidential flag
at the start"): a paper an agent token adds without uploading its PDF starts confidential, whichever way
it adds it (register_paper, REST POST /papers, import_bibtex, assign_citation_key). A PDF a member
uploads for it later keeps it confidential, and so does a member adding the same paper again; only a
member's flip opens it. The opposite case (the agent uploads the PDF itself):
test_an_agent_that_uploads_the_pdf_itself_gets_the_upload_rule.py."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, signed_in, temp_db, tiny_pdf  # noqa: F401
from reorg_agents_support import project_of

from sqa_papers import db

SCOPES = ("read", "register", "projects:read", "projects:write")
BIB = "@article{lamport78, title={Time, Clocks, and the Ordering of Events}, doi={10.1145/359545.359563}}"


def _setup(app):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    agent, _created = agent_client(app, owner, scopes=SCOPES, project_id=pid)
    return owner, pid, agent


def _tool(client, name, **args):
    resp = client.post(f"/api/v1/agent/tools/{name}", json=args)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _flags(pid: str) -> dict[str, tuple[bool, str]]:
    with db.connection() as conn:
        return {r["ref"]: (r["confidential"], r["source"]) for r in conn.execute(
            "SELECT p.ref, pp.confidential, pp.source FROM project_papers pp"
            " JOIN papers p ON p.id = pp.paper_id WHERE pp.project_id = %s", (pid,))}


def test_every_way_an_agent_adds_a_paper_without_its_pdf_starts_it_confidential(app):
    _owner, pid, agent = _setup(app)
    registered = _tool(agent, "register_paper", identifier="10.1234/agent.registered.2026")
    rest = agent.post(f"/api/projects/{pid}/papers", json={"identifier": "arXiv:2401.01234"})
    assert rest.status_code == 201, rest.text
    assert rest.json()["confidential"] is True
    assert _tool(agent, "import_bibtex", text=BIB)["created"] == 1
    cited = _tool(agent, "assign_citation_key", paper="10.1234/agent.cited.2026")

    flags = _flags(pid)
    assert len(flags) == 4 and all(confidential for confidential, _source in flags.values()), flags
    assert flags[registered["ref"]] == (True, "agent")
    assert flags[cited["paper_ref"]][0] is True
    listed = {p["ref"]: p["confidential"] for p in _tool(agent, "list_project_papers")["papers"]}
    assert listed == {ref: True for ref in flags}


def test_a_pdf_a_member_uploads_for_it_keeps_it_confidential_until_a_member_flips_it(app):
    owner, pid, agent = _setup(app)
    paper = _tool(agent, "register_paper", identifier="10.1234/agent.licensed.2026")
    again = owner.post(f"/api/projects/{pid}/papers", json={"identifier": "10.1234/agent.licensed.2026"})
    assert again.status_code == 201 and again.json()["already"] is True
    assert again.json()["confidential"] is True  # adding it again is no flip
    pdf = ("licensed.pdf", tiny_pdf("A publisher's licensed copy"), "application/pdf")
    up = owner.post(f"/api/projects/{pid}/papers/upload", data={"paper_id": paper["paper_id"]},
                    files={"file": pdf})
    assert up.status_code == 201, up.text
    assert up.json()["confidential"] is True
    listed = {p["ref"]: p["confidential"] for p in _tool(agent, "list_project_papers")["papers"]}
    assert listed[paper["ref"]] is True

    flipped = owner.patch(f"/api/projects/{pid}/papers/{paper['paper_id']}",
                          json={"confidential": False, "confirm": True})
    assert flipped.status_code == 200 and flipped.json()["confidential"] is False


def test_a_token_still_cannot_flip_the_flag_of_a_paper_it_added(app):
    _owner, pid, agent = _setup(app)
    paper = _tool(agent, "register_paper", identifier="10.1234/agent.noflip.2026")
    resp = agent.patch(f"/api/projects/{pid}/papers/{paper['paper_id']}",
                       json={"confidential": False, "confirm": True})
    assert resp.status_code == 403
    assert _flags(pid)[paper["ref"]][0] is True


def test_a_member_adding_by_identifier_still_starts_open(app):
    owner, pid, _agent = _setup(app)
    added = owner.post(f"/api/projects/{pid}/papers", json={"identifier": "10.1234/member.open.2026"})
    assert added.status_code == 201, added.text
    assert added.json()["confidential"] is False
