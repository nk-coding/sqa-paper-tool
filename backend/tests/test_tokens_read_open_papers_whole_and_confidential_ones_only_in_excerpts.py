"""Guard for the decision of 2026-12-11 (docs/PLAN.md §10, CLAUDE.md invariants): a project token
gets a paper its project holds non-confidentially whole (full text, PDF, no caps or budget, still
audited); a confidential project paper only in capped, budgeted excerpts — no full text, no PDF, and
paging through it runs into the budget; share-link guests list confidential papers (ADR 10) but open
no paper's reader or PDF; an
uploaded PDF without a public identifier starts confidential, and so does a paper a token adds without
its PDF (test_a_paper_an_agent_adds_without_its_pdf_starts_confidential.py)."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, override, signed_in, temp_db, tiny_pdf  # noqa: F401
from fastapi.testclient import TestClient
from reorg_agents_support import held_paper, project_of
from test_projects_support import share_link

from sqa_papers import blobs, db
from sqa_papers.config import settings

SCOPES = ("read", "register", "projects:read", "projects:write")


def _tool(client, name, **args):
    return client.post(f"/api/v1/agent/tools/{name}", json=args)


def _with_pdf(paper: dict) -> bytes:
    data = tiny_pdf(f"PDF of {paper['ref']}")
    with db.connection() as conn:
        conn.execute("UPDATE paper_files SET sha256 = %s WHERE id = %s",
                     (blobs.put(data), paper["current_file_id"]))
    return data


def _setup(app, **paper_kw):
    owner, _ = signed_in(app)
    pid = project_of(owner)
    agent, created = agent_client(app, owner, scopes=SCOPES, project_id=pid)
    return owner, pid, agent, created["token"]["id"], paper_kw


def test_a_token_reads_a_non_confidential_paper_whole(app):
    _owner, pid, agent, token_id, _ = _setup(app)
    paper = held_paper(pid, sentences=40, sentence_len=200)
    pdf = _with_pdf(paper)

    items, start = [], 0
    while start is not None:
        page = _tool(agent, "get_paper_text", paper=paper["ref"], start=start, limit=15)
        assert page.status_code == 200, page.text
        items += page.json()["items"]
        start = page.json()["next_start"]
    assert [i["key"] for i in items] == ["sec:1"] + [f"s:{i}" for i in range(40)]
    section = _tool(agent, "get_passage", paper=paper["ref"], item="sec:1").json()
    assert len(section["sentences"]) == 40 and not section["truncated"]
    assert sum(len(s["text"]) for s in section["sentences"]) > settings.external_max_chars
    assert base64_pdf(agent, paper) == pdf
    assert agent.get("/api/v1/agent/paper.pdf", params={"paper": paper["ref"]}).content == pdf
    with db.connection() as conn:
        tools = {r["tool"] for r in conn.execute("SELECT tool FROM audit_log WHERE token_id = %s",
                                                 (token_id,))}
    assert {"get_paper_text", "get_paper_pdf", "get_passage"} <= tools


def base64_pdf(agent, paper) -> bytes:
    import base64

    resp = _tool(agent, "get_paper_pdf", paper=paper["ref"])
    assert resp.status_code == 200, resp.text
    return base64.b64decode(resp.json()["pdf_base64"])


def test_a_confidential_paper_reaches_a_token_only_in_capped_budgeted_excerpts(app):
    _owner, pid, agent, _token, _ = _setup(app)
    secret = held_paper(pid, confidential=True, sentences=40, sentence_len=200)
    _with_pdf(secret)

    listed = _tool(agent, "list_project_papers").json()["papers"]
    assert [(p["ref"], p["confidential"]) for p in listed] == [(secret["ref"], True)]
    assert _tool(agent, "find_paper", query=secret["ref"]).json()["papers"]
    for name in ("get_paper_text", "get_paper_pdf"):
        refused = _tool(agent, name, paper=secret["ref"])
        assert refused.status_code == 403 and refused.json()["code"] == "confidential"
    assert agent.get("/api/v1/agent/paper.pdf", params={"paper": secret["ref"]}).status_code == 403
    section = _tool(agent, "get_passage", paper=secret["ref"], item="sec:1").json()
    assert section["truncated"] and len(section["sentences"]) <= settings.external_max_sentences
    with override(external_budget_chars_per_paper=3000):
        codes = [_tool(agent, "get_passage", paper=secret["ref"], item=f"s:{i}", around=5).status_code
                 for i in range(5, 40, 11)]
    assert codes[-1] == 429, codes


def test_share_link_guests_list_confidential_papers_but_read_no_paper(app):
    owner, pid, _agent, _token, _ = _setup(app)
    secret, open_ = held_paper(pid, confidential=True), held_paper(pid)
    link = share_link(owner, pid, "viewer")
    guest = TestClient(app, headers={"X-Share-Token": link["token"]})
    listed = guest.get(f"/api/projects/{pid}/papers")
    assert listed.status_code == 200, listed.text
    assert {p["ref"] for p in listed.json()} >= {open_["ref"], secret["ref"]}
    assert guest.get(f"/api/projects/{pid}/papers/{secret['id']}").status_code == 200
    for paper in (secret, open_):
        assert guest.get(f"/api/projects/{pid}/papers/{paper['id']}/pdf").status_code == 403


def test_an_uploaded_pdf_without_a_public_identifier_starts_confidential(app):
    owner, pid, agent, _token, _ = _setup(app)
    plain = owner.post(f"/api/projects/{pid}/papers/upload",
                       files={"file": ("draft.pdf", tiny_pdf("An unpublished draft without identifiers"),
                                       "application/pdf")})
    assert plain.status_code == 201, plain.text
    arxiv = owner.post(f"/api/projects/{pid}/papers/upload",
                       files={"file": ("p.pdf", tiny_pdf("arXiv:2402.54321v1 A public preprint"),
                                       "application/pdf")})
    assert arxiv.status_code == 201, arxiv.text
    added = _tool(agent, "register_paper", identifier="10.1234/agent.parity.2026")
    assert added.status_code == 200, added.text
    with db.connection() as conn:
        flags = {str(r["paper_id"]): r["confidential"] for r in conn.execute(
            "SELECT paper_id, confidential FROM project_papers WHERE project_id = %s", (pid,))}
    assert flags[str(plain.json()["id"])] is True
    assert flags[str(arxiv.json()["id"])] is True  # an id found in the PDF is no confirmed id (ADR 3 §2)
    assert flags[str(added.json()["paper_id"])] is True  # an agent added it without its PDF (2026-12-18)
