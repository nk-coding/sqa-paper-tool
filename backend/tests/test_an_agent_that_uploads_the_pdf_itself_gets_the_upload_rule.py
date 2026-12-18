"""The opposite of test_a_paper_an_agent_adds_without_its_pdf_starts_confidential.py (2026-12-18,
docs/develop/ingest.md "The confidential flag at the start"): when the agent uploads the PDF itself the
upload rule decides, as for a member: open if the paper has the DOI/arXiv id the project entered,
confidential without one (identifiers found in the file are only suggestions). A member's decision in
between is never overridden by a later agent upload."""
# ruff: noqa: F811

import base64

from db_fixtures import agent_client, app, signed_in, temp_db, tiny_pdf  # noqa: F401
from reorg_agents_support import project_of

SCOPES = ("read", "register", "projects:read", "projects:write")


def _setup(app):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    agent, _created = agent_client(app, owner, scopes=SCOPES, project_id=pid)
    return owner, pid, agent


def _tool(client, name, **args):
    resp = client.post(f"/api/v1/agent/tools/{name}", json=args)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _upload(agent, text: str, paper: str | None = None) -> dict:
    content = base64.b64encode(tiny_pdf(text)).decode()
    return _tool(agent, "upload_paper_pdf", content_base64=content, **({"paper": paper} if paper else {}))


def test_registering_by_doi_and_uploading_its_pdf_opens_the_paper(app):
    _owner, _pid, agent = _setup(app)
    paper = _tool(agent, "register_paper", identifier="10.1234/agent.own.pdf.2026")
    out = _upload(agent, "The agent's own copy of an open paper", paper=paper["ref"])
    assert out["paper"]["confidential"] is False
    listed = {p["ref"]: p["confidential"] for p in _tool(agent, "list_project_papers")["papers"]}
    assert listed[paper["ref"]] is False


def test_the_same_over_rest_upload(app):
    _owner, pid, agent = _setup(app)
    paper = _tool(agent, "register_paper", identifier="arXiv:2403.11111")
    up = agent.post(f"/api/projects/{pid}/papers/upload", data={"paper_id": paper["paper_id"]},
                    files={"file": ("p.pdf", tiny_pdf("The agent's own arXiv copy"), "application/pdf")})
    assert up.status_code == 201, up.text
    assert up.json()["confidential"] is False


def test_an_agent_uploaded_pdf_without_a_confirmed_identifier_starts_confidential(app):
    _owner, _pid, agent = _setup(app)
    out = _upload(agent, "arXiv:2402.54321v1 An identifier only inside the file")
    assert out["paper"]["confidential"] is True
    titled = _tool(agent, "register_paper", identifier="A paper known only by its title")
    out = _upload(agent, "Its PDF, from the agent", paper=titled["ref"])
    assert out["paper"]["confidential"] is True  # no DOI/arXiv id: the upload rule keeps it confidential


def test_a_members_decision_in_between_stays(app):
    owner, pid, agent = _setup(app)
    paper = _tool(agent, "register_paper", identifier="10.1234/agent.member.decided.2026")
    marked = owner.patch(f"/api/projects/{pid}/papers/{paper['paper_id']}", json={"confidential": True})
    assert marked.status_code == 200, marked.text
    out = _upload(agent, "Uploaded after a member said confidential", paper=paper["ref"])
    assert out["paper"]["confidential"] is True


def test_a_later_agent_upload_does_not_open_a_paper_a_member_gave_its_pdf(app):
    owner, pid, agent = _setup(app)
    paper = _tool(agent, "register_paper", identifier="10.1234/agent.member.pdf.2026")
    up = owner.post(f"/api/projects/{pid}/papers/upload", data={"paper_id": paper["paper_id"]},
                    files={"file": ("m.pdf", tiny_pdf("The member's copy"), "application/pdf")})
    assert up.status_code == 201, up.text
    out = _upload(agent, "A second version from the agent", paper=paper["ref"])
    assert out["paper"]["confidential"] is True
