"""Guard (ADR 10): the git projection carries confidential papers' evidence like open evidence (its
address, not its text): ``.sqa/claims.json`` lists it, and a push attaches and removes it like any
evidence. A push built on a sidecar from before ADR 10 (which never listed confidential evidence)
removes none of it. Every copy of ``sqa-refs.bib`` carrying every entry is pinned by
``test_every_copy_of_the_bib_carries_confidential_papers_entries.py``. Clones and zips carry only the
project's own files: the PDFs of the literature (confidential or not) live in the paper store and
never appear in either."""
# ruff: noqa: F811

import io
import json
import zipfile

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db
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


def _keys(cid: str, paper: dict) -> set[str]:
    with db.connection() as conn:
        items = evidence.for_claims(conn, [cid])[cid]
    return {e["item_key"] for e in items if e["paper_ref"] == paper["ref"]}


def test_the_sidecar_lists_confidential_evidence_and_a_push_attaches_and_removes_it(app, fakes):
    _client, _owner, pid, cid, secret, public, _keys_ = _setup(app, fakes)
    with db.connection() as conn:
        base = sidecar.export_claims(conn, pid)
    doc = json.loads(base)
    exported = doc["claims"][0]["evidence"]
    assert {e["address"] for e in exported} == {f"{secret['ref']}#s:2", f"{public['ref']}#s:2"}
    assert "Attention sentence" not in json.dumps(exported)  # addresses and notes, never item text
    doc["claims"][0]["evidence"] = [{"address": f"{public['ref']}#s:2"},
                                    {"address": f"{secret['ref']}#s:7", "note": "pushed"}]
    with db.connection() as conn:
        sidecar.import_claims(conn, pid, json.dumps(doc).encode(), base=base)
    assert _keys(cid, secret) == {"s:7"}  # s:2 was in the base and is gone from the push


def test_a_push_on_a_sidecar_from_before_adr_10_keeps_confidential_evidence(app, fakes):
    _client, _owner, pid, cid, secret, public, _keys_ = _setup(app, fakes)
    with db.connection() as conn:
        doc = json.loads(sidecar.export_claims(conn, pid))
    doc["claims"][0]["evidence"] = [e for e in doc["claims"][0]["evidence"] if public["ref"] in e["address"]]
    old = json.dumps(doc).encode()  # what a clone made before ADR 10 was shown
    with db.connection() as conn:
        sidecar.import_claims(conn, pid, old, base=old)
    assert _keys(cid, secret) == {"s:2"}
    assert _evidence_refs(pid, cid) == {secret["ref"], public["ref"]}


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
