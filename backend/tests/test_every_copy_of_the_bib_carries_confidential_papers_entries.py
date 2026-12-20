"""Guard (ADR 10, 2026-12-20): a confidential paper's flag protects its PDF and full text, not its BibTeX
entry. Every ``sqa-refs.bib`` carries every project paper's entry, confidential ones with or without a
confirmed public identifier: the git tree, ZIP downloads, the raw route, what agent tokens read
(``read_project_file``, the project search, ``GET /bib``) and share-link guests' copies, so a build
outside the platform resolves every ``\\cite``. The paper's PDF and full text stay withheld from tokens."""
# ruff: noqa: F811

import io
import zipfile

import pytest
from db_fixtures import agent_client, app, signed_in, temp_db  # noqa: F401
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb
from reorg_agents_support import held_paper
from writing_fakes import add_file, fakes, make_project  # noqa: F401

from sqa_papers import db, identifiers
from sqa_papers.projects import share
from sqa_papers.writing import refs


def _setup(app):
    client, owner = signed_in(app)
    pid = make_project(owner)
    public, unconfirmed = held_paper(pid, confidential=True), held_paper(pid, confidential=True)
    with db.connection() as conn:
        conn.execute("UPDATE papers SET arxiv_id = split_part(ref, ':', 2) WHERE id = %s", (public["id"],))
        conn.execute("UPDATE papers SET ref = %s, metadata = %s WHERE id = %s",  # an upload: only suggested
                     (identifiers.new_sqa_ref(), Jsonb({"suggested": {"doi": "10.5555/found.inside"}}),
                      unconfirmed["id"]))
        keys = [refs.add(conn, pid, user_id=str(owner["id"]), paper_id=str(p["id"]))["key"]
                for p in (public, unconfirmed)]
        link = share.create_link(conn, pid, "viewer", "guests", None, str(owner["id"]))
    token, _ = agent_client(app, client, scopes=("projects:read", "read"), project_id=pid)
    guest = TestClient(app, headers={"X-Share-Token": link["token"]})
    return client, token, guest, pid, public, keys


def _has(text: str, key: str) -> bool:
    return "{" + key + "," in text


def test_tokens_and_guests_read_every_entry(app, fakes):
    _client, token, guest, pid, _public, keys = _setup(app)
    read = token.post("/api/v1/agent/tools/read_project_file", json={"path": refs.BIB_PATH}).json()
    assert all(_has(read["text"], k) for k in keys) and "omitted" not in read["text"]
    for api in (token, guest):
        assert set(keys) <= {e["key"] for e in api.get(f"/api/projects/{pid}/bib").json()}


def test_raw_reads_zips_the_git_tree_and_the_search_carry_every_entry(app, fakes):
    if not fakes.real:
        pytest.skip("the git tree and A's routes need the real file store")
    client, token, guest, pid, _public, keys = _setup(app)
    from sqa_papers.gitrepo import snapshot

    with db.connection() as conn:
        tree = snapshot.collect(conn, pid)[refs.BIB_PATH].decode()
        bib_id = str(refs.P.file_by_path(conn, pid, refs.BIB_PATH)["id"])
    assert all(_has(tree, k) for k in keys)
    for api in (client, token, guest):
        raw = api.get(f"/api/projects/{pid}/files/{bib_id}/raw").text
        assert all(_has(raw, k) for k in keys)
        zipped = api.get(f"/api/projects/{pid}/download.zip")
        assert zipped.status_code == 200, zipped.text
        bib = zipfile.ZipFile(io.BytesIO(zipped.content)).read(refs.BIB_PATH).decode()
        assert all(_has(bib, k) for k in keys)
    found = token.post("/api/v1/agent/tools/search_project", json={"query": "{" + keys[1] + ","}).json()
    assert [f["path"] for f in found["files"]] == [refs.BIB_PATH]
    searched = guest.get(f"/api/projects/{pid}/search", params={"q": "{" + keys[1] + ","})
    assert searched.status_code == 200 and [f["path"] for f in searched.json()["files"]] == [refs.BIB_PATH]


def test_the_papers_pdf_and_text_stay_withheld(app, fakes):
    _client, token, _guest, _pid, public, _keys = _setup(app)
    for name in ("get_paper_text", "get_paper_pdf"):
        refused = token.post(f"/api/v1/agent/tools/{name}", json={"paper": public["ref"]})
        assert refused.status_code == 403 and refused.json()["code"] == "confidential"
