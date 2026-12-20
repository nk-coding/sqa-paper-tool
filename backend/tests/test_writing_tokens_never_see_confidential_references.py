"""Guard: confidential papers stay in the managed bibliography (members compile with it), but agent
tokens never see those without a confirmed public identifier in sqa-refs.bib read through the tools or
in ``GET /bib`` (with one, the entry is published metadata and shows, guard
``test_a_confidential_paper_with_a_public_identifier_keeps_its_entry_in_exported_bibs.py``), and cannot
run the uncapped internal verification. As claim evidence tokens may use them (decision 2026-12-11), but get
their item text only through the capped paper tools: claim views show it as address and locator."""
# ruff: noqa: F811

from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import claims, refs
from sqa_papers.writing.project import Who


def _setup(app, fakes):
    client, owner = signed_in(app)
    pid = make_project(owner)
    token, _ = agent_client(app, client, scopes=("projects:read", "projects:write"), project_id=pid)
    secret, public = held_paper(pid, confidential=True), held_paper(pid)
    with db.connection() as conn:
        keys = {
            p["ref"]: refs.add(conn, pid, user_id=str(owner["id"]), paper_id=str(p["id"]))["key"]
            for p in (secret, public)
        }
        bib = fakes.docs.read_text(conn, refs.P.file_by_path(conn, pid, refs.BIB_PATH)["id"])
    return client, token, owner, pid, secret, public, keys, bib


def test_tokens_read_the_bib_without_confidential_entries(app, fakes):
    _client, token, _owner, pid, secret, public, keys, bib = _setup(app, fakes)
    entry = "{" + keys[secret["ref"]] + ","
    assert entry in bib and secret["title"] in bib  # the live file is complete
    seen = token.post("/api/v1/agent/tools/read_project_file", json={"path": "sqa-refs.bib"})
    assert seen.status_code == 200, seen.text
    assert "{" + keys[public["ref"]] + "," in seen.json()["text"]
    assert entry not in seen.json()["text"] and secret["title"] not in seen.json()["text"]
    rows = token.get(f"/api/projects/{pid}/bib")
    assert rows.status_code == 200, rows.text
    assert {r["key"] for r in rows.json()} == {keys[public["ref"]]}


def test_tokens_get_confidential_evidence_without_text_and_no_internal_verification(app, fakes):
    client, token, owner, pid, secret, public, keys, _bib = _setup(app, fakes)
    fid = add_file(fakes, pid, "main.tex", f"Attention sentence 2 \\cite{{{keys[secret['ref']]}}}.\n")
    with db.connection() as conn:
        who = Who(project_id=pid, role="owner", user_id=str(owner["id"]))
        claim = claims.create(
            conn,
            who,
            file_id=fid,
            start=0,
            end=20,
            evidence_refs=[{"paper": f"{secret['ref']}#s:2"}, {"paper": f"{public['ref']}#s:2"}],
        )
    member_view = client.get(f"/api/projects/{pid}/claims")
    if member_view.status_code == 200:  # the session gate of stream A
        assert len(member_view.json()[0]["evidence"]) == 2
    listed = token.get(f"/api/projects/{pid}/claims").json()
    by_ref = {e["paper_ref"]: e for e in listed[0]["evidence"]}
    assert set(by_ref) == {secret["ref"], public["ref"]}
    assert "text" not in by_ref[secret["ref"]] and by_ref[public["ref"]]["text"]
    assert token.post(f"/api/projects/{pid}/claims/{claim['id']}/verify").status_code == 403
    assert token.post(f"/api/projects/{pid}/claims/{claim['id']}/suggest-evidence").status_code == 403
    attach = token.post(
        f"/api/projects/{pid}/claims/{claim['id']}/evidence", json={"paper": secret["ref"], "item_key": "s:3"}
    )
    assert attach.status_code == 201, attach.text
