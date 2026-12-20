"""Guard: a paper's BibTeX entry over REST and the agent tools. Share-link guests never see a
confidential paper's entry (404 like an unknown paper); agent tokens do (entries are metadata, not
paper content; decision 2026-12-11, docs/PLAN.md §10); tokens read with ``projects:read`` and get,
set (also a new key, cited keys only with rename_citations) and reset with ``projects:write``, the
same rules as the UI; guests only read. A paper cited through a user .bib entry is shown from that
file, read-only; saving it is refused with the file and line of that entry and the way out."""
# ruff: noqa: F811

from urllib.parse import quote

from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from reorg_agents_support import held_paper
from test_projects_support import share_link
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import refs


def _tool(client, name, **args):
    return client.post(f"/api/v1/agent/tools/{name}", json=args)


def _setup(app):
    client, owner = signed_in(app)
    pid = make_project(owner)
    secret, public = held_paper(pid, confidential=True), held_paper(pid)
    with db.connection() as conn:
        refs.regenerate(conn, pid)
    return client, pid, secret, public


def test_guests_never_see_a_confidential_entry_but_tokens_do(app, fakes):
    client, pid, secret, public = _setup(app)
    token, _ = agent_client(app, client, scopes=("projects:read", "projects:write"), project_id=pid)
    guest = TestClient(app, headers={"X-Share-Token": share_link(client, pid, "editor")["token"],
                                     "X-Guest-Name": quote("Gast")})
    assert client.get(f"/api/projects/{pid}/papers/{secret['id']}/bibtex").status_code == 200
    assert guest.get(f"/api/projects/{pid}/papers/{secret['id']}/bibtex").status_code == 404
    for who in (token, guest):
        assert who.get(f"/api/projects/{pid}/papers/{public['id']}/bibtex").status_code == 200
    assert token.get(f"/api/projects/{pid}/papers/{secret['id']}/bibtex").status_code == 200
    assert _tool(token, "get_paper_bibtex", paper=secret["ref"]).status_code == 200
    assert _tool(token, "reset_paper_bibtex", paper=secret["ref"]).status_code == 200
    assert guest.put(f"/api/projects/{pid}/papers/{public['id']}/bibtex",
                     json={"text": "@misc{x, title={A}}"}).status_code == 403


def test_tokens_edit_entries_with_the_write_scope_only(app, fakes):
    client, pid, _secret, public = _setup(app)
    reader, _ = agent_client(app, client, scopes=("projects:read",), project_id=pid)
    writer, _ = agent_client(app, client, scopes=("projects:read", "projects:write"), project_id=pid)
    seen = _tool(reader, "get_paper_bibtex", paper=public["ref"])
    assert seen.status_code == 200, seen.text
    key, text = seen.json()["key"], seen.json()["text"]
    assert _tool(reader, "set_paper_bibtex", paper=public["ref"], bibtex=text).status_code == 403

    add_file(fakes, pid, "main.tex", f"As shown \\cite{{{key}}}.\n")
    renamed = text.replace("{" + key + ",", "{agentkey2024,", 1).replace("@misc", "@article").replace(
        "@article", "@book")
    refused = _tool(writer, "set_paper_bibtex", paper=public["ref"], bibtex=renamed)
    assert refused.status_code == 409 and refused.json()["code"] == "key_cited"
    done = _tool(writer, "set_paper_bibtex", paper=public["ref"], bibtex=renamed, rename_citations=True)
    assert done.status_code == 200, done.text
    assert done.json()["key"] == "agentkey2024" and done.json()["renamed_in"] == ["main.tex"]
    assert done.json()["overridden"] and done.json()["text"].startswith("@book{agentkey2024,")
    back = _tool(writer, "reset_paper_bibtex", paper=public["ref"])
    assert back.status_code == 200 and not back.json()["overridden"] and back.json()["key"] == "agentkey2024"
    bad = _tool(writer, "set_paper_bibtex", paper=public["ref"], bibtex="@book{k,\n title = {A}")
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_bibtex"
    assert bad.json()["detail"].startswith("Line ")


def test_an_entry_from_a_user_bib_is_shown_read_only(app, fakes):
    client, pid, _secret, public = _setup(app)
    arxiv_id = public["ref"].split(":", 1)[1]
    entry = f"@article{{mine2020,\n  title = {{Own title}},\n  eprint = {{{arxiv_id}}},\n}}"
    bib = add_file(fakes, pid, "refs/own.bib", "% my refs\n\n" + entry + "\n")
    add_file(fakes, pid, "main.tex", "As shown \\cite{mine2020}.\n")
    seen = client.get(f"/api/projects/{pid}/papers/{public['id']}/bibtex")
    assert seen.status_code == 200, seen.text
    body = seen.json()
    assert (body["mode"], body["key"], body["bib_path"]) == ("user", "mine2020", "refs/own.bib")
    assert body["line"] == 3
    assert body["text"].strip() == entry
    put = client.put(f"/api/projects/{pid}/papers/{public['id']}/bibtex", json={"text": entry})
    assert put.status_code == 409 and put.json()["code"] == "defined_in_user_bib"
    assert "refs/own.bib, line 3" in put.json()["detail"]  # where to fix it, and how
    assert "delete it from refs/own.bib" in put.json()["detail"] and "'mine2020'" in put.json()["detail"]
    fakes.docs.texts[bib] = "% my refs\n"  # the way out the refusal names: delete it there, set it here
    moved = client.put(f"/api/projects/{pid}/papers/{public['id']}/bibtex", json={"text": entry})
    assert moved.status_code == 200 and moved.json()["mode"] == "managed", moved.text
    with db.connection() as conn:
        assert refs.unresolved(conn, pid) == []
