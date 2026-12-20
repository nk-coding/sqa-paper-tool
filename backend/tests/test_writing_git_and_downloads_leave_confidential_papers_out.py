"""Guard: confidential papers never leave the platform through the git projection or downloads.
The committed ``sqa-refs.bib`` omits the entries of those without a confirmed public identifier (its
header says how many and why; with one, the entry is published metadata and stays in, guard
``test_a_confidential_paper_with_a_public_identifier_keeps_its_entry_in_exported_bibs.py``) and
``.sqa/claims.json`` omits every confidential paper's evidence; a push never removes that evidence and
cannot attach any.
Tokens and guests read the same filtered bib through the raw route and the zip download; members and
compiles keep the full file. Clones and zips carry only the project's own files: the PDFs of the
literature (confidential or not) live in the paper store and never appear in either."""
# ruff: noqa: F811

import io
import json
import zipfile

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from reorg_agents_support import held_paper
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
from sqa_papers.projects import share
from sqa_papers.writing import claims, evidence, refs, sidecar
from sqa_papers.writing.project import Who


def _setup(app, fakes):
    client, owner = signed_in(app)
    pid = make_project(owner)
    secret, public = held_paper(pid, confidential=True), held_paper(pid)
    with db.connection() as conn:
        keys = {
            p["ref"]: refs.add(conn, pid, user_id=str(owner["id"]), paper_id=str(p["id"]))["key"]
            for p in (secret, public)
        }
    fid = add_file(fakes, pid, "main.tex", "Attention sentence 2 matters.\n")
    with db.connection() as conn:
        claim = claims.create(
            conn,
            Who(project_id=pid, role="owner", user_id=str(owner["id"])),
            file_id=fid,
            start=0,
            end=20,
            evidence_refs=[{"paper": f"{secret['ref']}#s:2"}, {"paper": f"{public['ref']}#s:2"}],
        )
    return client, owner, pid, str(claim["id"]), secret, public, keys


def _evidence_refs(pid: str, claim_id: str) -> set[str]:
    with db.connection() as conn:
        return {e["paper_ref"] for e in evidence.for_claims(conn, [claim_id])[claim_id]}


def test_the_sidecar_omits_confidential_evidence_and_a_push_keeps_it(app, fakes):
    _client, _owner, pid, cid, secret, public, _keys = _setup(app, fakes)
    with db.connection() as conn:
        doc = json.loads(sidecar.export_claims(conn, pid))
    exported = doc["claims"][0]["evidence"]
    assert [e["address"] for e in exported] == [f"{public['ref']}#s:2"]
    assert secret["ref"] not in json.dumps(doc)
    doc["claims"][0]["evidence"] = [*exported, {"address": f"{secret['ref']}#s:7", "note": "pushed"}]
    with db.connection() as conn:
        sidecar.import_claims(conn, pid, json.dumps(doc).encode())
    with db.connection() as conn:
        keys = {
            e["item_key"] for e in evidence.for_claims(conn, [cid])[cid] if e["paper_ref"] == secret["ref"]
        }
    assert keys == {"s:2"}  # kept, and the pushed confidential address was not attached
    assert _evidence_refs(pid, cid) == {secret["ref"], public["ref"]}


def test_external_files_carry_a_bib_without_confidential_entries(app, fakes):
    _client, _owner, pid, _cid, secret, public, keys = _setup(app, fakes)
    with db.connection() as conn:
        row = refs.P.file_by_path(conn, pid, refs.BIB_PATH)
        live = refs.P.read_text(conn, row["id"])
        files = [
            {"path": refs.BIB_PATH, "kind": "text", "generated": row["generated"], "data": live.encode()}
        ]
        out = refs.external_files(conn, pid, files)[0]["data"].decode()
    assert "{" + keys[secret["ref"]] + "," in live  # the live file (and compiles) stay complete
    assert "{" + keys[secret["ref"]] + "," not in out and secret["title"] not in out
    assert "{" + keys[public["ref"]] + "," in out
    assert out.startswith(refs.HEADER) and "% 1 entry of confidential papers omitted" in out


def test_git_snapshots_and_external_downloads_leave_confidential_papers_out(app, fakes):
    if not fakes.real:
        pytest.skip("the git tree and A's routes need the real file store")
    client, owner, pid, _cid, secret, public, keys = _setup(app, fakes)
    from sqa_papers.gitrepo import snapshot

    with db.connection() as conn:
        tree = snapshot.collect(conn, pid)
        bib_id = str(refs.P.file_by_path(conn, pid, refs.BIB_PATH)["id"])
        link = share.create_link(conn, pid, "viewer", "guests", None, str(owner["id"]))
    entry = "{" + keys[secret["ref"]] + ","
    assert (
        entry not in tree[refs.BIB_PATH].decode() and secret["ref"] not in tree[snapshot.CLAIMS_PATH].decode()
    )
    token, _ = agent_client(app, client, scopes=("projects:read",), project_id=pid)
    guest = TestClient(app, headers={"X-Share-Token": link["token"]})
    for api, full in ((client, True), (token, False), (guest, False)):
        raw = api.get(f"/api/projects/{pid}/files/{bib_id}/raw")
        assert raw.status_code == 200, raw.text
        assert (entry in raw.text) is full and "{" + keys[public["ref"]] + "," in raw.text
        zipped = api.get(f"/api/projects/{pid}/download.zip")
        assert zipped.status_code == 200, zipped.text
        bib = zipfile.ZipFile(io.BytesIO(zipped.content)).read(refs.BIB_PATH).decode()
        assert (entry in bib) is full


def test_clones_and_zips_carry_only_the_projects_own_files_never_literature_pdfs(app, fakes):
    if not fakes.real:
        pytest.skip("the git tree and A's routes need the real file store")
    client, _owner, pid, _cid, _secret, _public, _keys = _setup(app, fakes)
    from sqa_papers.gitrepo import snapshot

    own = {"main.tex", refs.BIB_PATH}
    with db.connection() as conn:
        tree = snapshot.collect(conn, pid)
    assert set(tree) == own | {snapshot.CLAIMS_PATH}
    zipped = client.get(f"/api/projects/{pid}/download.zip")
    assert zipped.status_code == 200, zipped.text
    names = {n for n in zipfile.ZipFile(io.BytesIO(zipped.content)).namelist() if not n.endswith("/")}
    assert names == own and not any(n.lower().endswith(".pdf") for n in names | set(tree))
