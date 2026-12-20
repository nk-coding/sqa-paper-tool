"""Guard (decision 2026-12-20): a confidential paper whose public identifier (DOI, arXiv id) is confirmed
keeps its entry in every ``sqa-refs.bib`` that leaves the platform: the git tree, ZIP downloads and what
agent tokens read (raw route, ``read_project_file``, the project search, ``GET /bib``), so a build outside
the platform resolves its ``\\cite``. A confidential paper without one (an ``sqa:`` id; identifiers found
inside its PDF are only suggestions) stays out, and the header counts it. Share-link guests' own copies
(raw route, ZIP) keep leaving out every confidential paper. The paper's PDF and full text stay withheld
from tokens exactly as before; members and compiles keep the complete file."""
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


def test_tokens_read_the_entry_of_a_confidential_paper_with_a_public_identifier(app, fakes):
    _client, token, guest, pid, _public, (public_key, unconfirmed_key) = _setup(app)
    read = token.post("/api/v1/agent/tools/read_project_file", json={"path": refs.BIB_PATH}).json()
    assert _has(read["text"], public_key) and not _has(read["text"], unconfirmed_key)
    assert "% 1 entry of confidential papers omitted" in read["text"] and refs.WHY_UNCONFIRMED in read["text"]
    keys = {e["key"] for e in token.get(f"/api/projects/{pid}/bib").json()}
    assert public_key in keys and unconfirmed_key not in keys
    guest_keys = {e["key"] for e in guest.get(f"/api/projects/{pid}/bib").json()}
    assert guest_keys.isdisjoint({public_key, unconfirmed_key})
    with db.connection() as conn:
        row = refs.P.file_by_path(conn, pid, refs.BIB_PATH)
        full = refs.visible_text(conn, pid, row, external=False)
        guests = refs.visible_text(conn, pid, row, external=True, guest=True)
    assert _has(full, public_key) and _has(full, unconfirmed_key)  # members and compiles
    assert not _has(guests, public_key) and not _has(guests, unconfirmed_key) and refs.WHY_GUEST in guests


def test_raw_reads_zips_the_git_tree_and_the_search_carry_it_but_guests_copies_do_not(app, fakes):
    if not fakes.real:
        pytest.skip("the git tree and A's routes need the real file store")
    client, token, guest, pid, _public, (public_key, unconfirmed_key) = _setup(app)
    from sqa_papers.gitrepo import snapshot

    with db.connection() as conn:
        tree = snapshot.collect(conn, pid)[refs.BIB_PATH].decode()
        bib_id = str(refs.P.file_by_path(conn, pid, refs.BIB_PATH)["id"])
    assert _has(tree, public_key) and not _has(tree, unconfirmed_key)
    for api, shown, kept in ((client, True, True), (token, True, False), (guest, False, False)):
        raw = api.get(f"/api/projects/{pid}/files/{bib_id}/raw").text
        assert (_has(raw, public_key), _has(raw, unconfirmed_key)) == (shown, kept)
        zipped = api.get(f"/api/projects/{pid}/download.zip")
        assert zipped.status_code == 200, zipped.text
        bib = zipfile.ZipFile(io.BytesIO(zipped.content)).read(refs.BIB_PATH).decode()
        assert (_has(bib, public_key), _has(bib, unconfirmed_key)) == (shown, kept)
    found = token.post("/api/v1/agent/tools/search_project", json={"query": "{" + public_key + ","}).json()
    assert [f["path"] for f in found["files"]] == [refs.BIB_PATH]
    searched = guest.get(f"/api/projects/{pid}/search", params={"q": "{" + public_key + ","})
    assert searched.status_code == 200 and searched.json()["files"] == [], searched.text


def test_the_papers_pdf_and_text_stay_withheld(app, fakes):
    _client, token, _guest, _pid, public, _keys = _setup(app)
    for name in ("get_paper_text", "get_paper_pdf"):
        refused = token.post(f"/api/v1/agent/tools/{name}", json={"paper": public["ref"]})
        assert refused.status_code == 403 and refused.json()["code"] == "confidential"
