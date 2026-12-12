"""Guard (REORG §1/§4): chats and reports belong to a project. They live under
``/api/projects/{id}/chats|reports`` (the global routes are gone), only members reach them (no agent
tokens, no guests), a chat or report of one project is unknown under another, the chat's scope is
the project's papers (confidential ones included: the chat is internal), and the project tools join
only when the project has a manuscript. Report exports use the project's managed citation keys."""
# ruff: noqa: F811

from db_fixtures import app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper, member, project_of, token_for

from sqa_papers import db
from sqa_papers.chat import engine, project_tools
from sqa_papers.writing import refs


def test_chats_are_reached_only_through_their_project(app):
    owner, _ = signed_in(app)
    outsider, _ = signed_in(app)
    pid, other = project_of(owner, "A"), project_of(owner, "B")
    chat = owner.post(f"/api/projects/{pid}/chats", json={"title": "Related work"})
    assert chat.status_code == 201, chat.text
    cid = chat.json()["id"]
    assert chat.json()["project_id"] == pid
    assert owner.get(f"/api/projects/{pid}/chats/{cid}").status_code == 200
    assert owner.get(f"/api/projects/{other}/chats/{cid}").status_code == 404
    assert [c["id"] for c in owner.get(f"/api/projects/{other}/chats").json()] == []
    assert outsider.get(f"/api/projects/{pid}/chats").status_code == 404
    assert owner.get(f"/api/chats/{cid}").status_code == 404 and owner.get("/api/chats").status_code == 404
    token, _ = token_for(app, owner, pid, scopes=("read", "projects:read"))
    assert token.get(f"/api/projects/{pid}/chats").status_code == 403


def test_a_chat_cannot_be_narrowed_to_papers_of_another_project(app):
    owner, _ = signed_in(app)
    pid, other = project_of(owner, "A"), project_of(owner, "B")
    foreign = held_paper(other)
    resp = owner.post(f"/api/projects/{pid}/chats", json={"paper_ids": [str(foreign["id"])]})
    assert resp.status_code == 400


def test_the_chat_scope_is_the_projects_papers_and_project_tools_need_a_manuscript(app):
    owner, _ = signed_in(app)
    pid, survey = project_of(owner, "Paper"), project_of(owner, "Survey", manuscript=False)
    open_, secret = held_paper(pid), held_paper(pid, confidential=True)
    held_paper(survey)
    chat = owner.post(f"/api/projects/{pid}/chats", json={}).json()
    scope = engine._scope_of(chat)
    assert set(scope.ids) == {str(open_["id"]), str(secret["id"])}  # internal: confidential included
    assert "Paper" in scope.name
    assert project_tools.has_manuscript(pid) and not project_tools.has_manuscript(survey)
    assert set(project_tools.PROJECT_TOOLS) <= set(project_tools.tool_names(True))
    assert not set(project_tools.PROJECT_TOOLS) & set(project_tools.tool_names(False))


def test_reports_are_private_shareable_with_members_and_export_managed_keys(app):
    owner, _ = signed_in(app)
    colleague_client, colleague = signed_in(app)
    pid, other = project_of(owner, "A"), project_of(owner, "B")
    member(owner, pid, colleague, "viewer")
    paper = held_paper(pid)
    with db.connection() as conn:
        key = refs.assign_keys(conn, pid, [paper])[str(paper["id"])]
    source = {"no": 1, "paper_id": str(paper["id"]), "ref": paper["ref"], "key": "s:1",
              "address": f"{paper['ref']}#s:1", "quote": "Attention sentence 1"}
    rep = owner.post(f"/api/projects/{pid}/reports",
                     json={"title": "Draft", "markdown": "Claim [Source 1].", "sources": [source]})
    assert rep.status_code == 201, rep.text
    url = f"/api/projects/{pid}/reports/{rep.json()['id']}"
    assert colleague_client.get(url).status_code == 404
    assert owner.get(f"/api/projects/{other}/reports/{rep.json()['id']}").status_code == 404
    assert owner.post(f"{url}/share", json={"all": True}).status_code == 200
    assert colleague_client.get(url).status_code == 200
    listed = colleague_client.get(f"/api/projects/{pid}/reports").json()
    assert [r["id"] for r in listed] == [rep.json()["id"]]
    assert owner.get(f"/api/projects/{other}/reports").json() == []
    bib = owner.get(f"{url}/export", params={"format": "bib"})
    assert bib.status_code == 200 and "{" + key + "," in bib.text
    assert owner.get("/api/reports").status_code == 404
