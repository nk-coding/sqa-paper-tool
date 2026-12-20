"""Guard: external agents edit projects only with ``projects:write``, only as members with the
editor role, only with a unique exact match — and every call is audited with its project."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db

TEXT = "Intro text. Results are good.\nResults table.\n"


def _tool(client, name, **args):
    return client.post(f"/api/v1/agent/tools/{name}", json=args)


def test_edits_need_the_write_scope_and_an_editor_membership(app, fakes):
    user, owner = signed_in(app)
    pid = make_project(owner)
    reader, _ = agent_client(app, user, scopes=("projects:read",), project_id=pid)
    writer, created = agent_client(app, user, scopes=("projects:read", "projects:write"), project_id=pid)
    fid = add_file(fakes, pid, "main.tex", TEXT)

    assert (
        _tool(reader, "read_project_file", path="main.tex").json()["text"]
        == TEXT.rstrip("\n") + "\n"
    )
    resp = _tool(reader, "edit_project_file", path="main.tex", find="good", replace="great")
    assert resp.status_code == 403
    assert fakes.docs.texts[fid] == TEXT

    resp = _tool(writer, "edit_project_file", path="main.tex", find="Results", replace="X")
    assert resp.status_code == 409 and resp.json()["code"] == "ambiguous"
    resp = _tool(writer, "edit_project_file", path="main.tex", find="good", replace="great")
    assert resp.status_code == 200, resp.text
    assert fakes.docs.texts[fid] == TEXT.replace("good", "great")
    actor = fakes.docs.writes[-1][2]
    assert (actor.origin, actor.token_id, actor.user_id) == (
        "token",
        created["token"]["id"],
        str(owner["id"]),
    )

    with db.connection() as conn:
        rows = conn.execute(
            "SELECT tool, status, project_id FROM audit_log WHERE token_id = %s ORDER BY id",
            (created["token"]["id"],),
        ).fetchall()
    assert [(r["tool"], r["status"], str(r["project_id"])) for r in rows] == [
        ("edit_project_file", "ambiguous", pid),
        ("edit_project_file", "ok", pid),
    ]


def test_non_members_and_viewers_cannot_touch_a_project(app, fakes):
    owner_client, owner = signed_in(app)
    other_client, other = signed_in(app)
    pid = make_project(owner, {str(other["id"]): "editor"})
    fid = add_file(fakes, pid, "main.tex", TEXT)
    outsider_client, _ = signed_in(app)
    outsider, _ = agent_client(app, outsider_client, scopes=("projects:read", "projects:write"))
    viewer, _ = agent_client(app, other_client, scopes=("projects:read", "projects:write"), project_id=pid)
    with db.connection() as conn:  # demoted after the token was made: it acts with the viewer role
        conn.execute("UPDATE project_members SET role = 'viewer' WHERE project_id = %s AND user_id = %s",
                     (pid, other["id"]))

    assert outsider.get(f"/api/projects/{pid}/files").status_code == 404
    assert _tool(outsider, "get_project").json()["project_id"] != pid
    assert _tool(viewer, "read_project_file", path="main.tex").status_code == 200
    resp = _tool(viewer, "write_project_file", path="main.tex", content="gone")
    assert resp.status_code == 403
    assert fakes.docs.texts[fid] == TEXT


def test_writing_a_file_replaces_it_and_generated_files_stay_read_only(app, fakes):
    user, owner = signed_in(app)
    pid = make_project(owner)
    writer, _ = agent_client(app, user, scopes=("projects:read", "projects:write"), project_id=pid)
    fid = add_file(fakes, pid, "main.tex", TEXT)
    with db.connection() as conn:
        fakes.store.create_text_file(
            conn, pid, "sqa-refs.bib", "@misc{a,}\n", fakes.actor("system"), generated="sqa-refs"
        )
    assert (
        _tool(writer, "write_project_file", path="main.tex", content="New.\n").status_code == 200
    )
    assert fakes.docs.texts[fid] == "New.\n"
    resp = _tool(writer, "write_project_file", path="sqa-refs.bib", content="x")
    assert resp.status_code == 409 and resp.json()["code"] == "read_only"


def test_claim_evidence_from_tokens_may_name_confidential_papers_and_read_it_within_the_budget(app, fakes):
    user, owner = signed_in(app)
    pid = make_project(owner)
    writer, made = agent_client(app, user, scopes=("projects:read", "projects:write"), project_id=pid)
    fid = add_file(fakes, pid, "main.tex", "Attention sentence 1 matters \\cite{x}.\n")
    secret, public = held_paper(pid, confidential=True), held_paper(pid)
    from sqa_papers.writing import claims
    from sqa_papers.writing.project import Who

    with db.connection() as conn:
        who = Who(project_id=pid, role="owner", user_id=str(owner["id"]))
        claim = claims.create(
            conn,
            who,
            file_id=fid,
            start=0,
            end=30,
            evidence_refs=[{"paper": secret["ref"], "item_key": "s:1"}],
        )
    resp = _tool(  # decision 2026-12-11: tokens may use confidential papers as evidence
        writer, "add_claim_evidence", claim=claim["id"], paper=secret["ref"], item_key="s:2"
    )
    assert resp.status_code == 200, resp.text
    resp = _tool(writer, "add_claim_evidence", claim=claim["id"], paper=f"{public['ref']}#s:2")
    assert resp.status_code == 200, resp.text
    listed = _tool(writer, "list_project_claims").json()["claims"]
    assert sorted(e["address"] for e in listed[0]["evidence"]) == sorted(
        [f"{secret['ref']}#s:1", f"{secret['ref']}#s:2", f"{public['ref']}#s:2"])
    assert all(e["text"] for e in listed[0]["evidence"])  # confidential text charged (ADR 10)
    with db.connection() as conn:
        charged = conn.execute("SELECT paper_id, chars_returned FROM audit_log WHERE token_id = %s "
                               "AND tool = 'list_project_claims' AND paper_id IS NOT NULL",
                               (made["token"]["id"],)).fetchall()
    secret_text = sum(len(e["text"]) for e in listed[0]["evidence"] if e["confidential"])
    assert [(str(r["paper_id"]), r["chars_returned"]) for r in charged] == [(str(secret["id"]), secret_text)]
