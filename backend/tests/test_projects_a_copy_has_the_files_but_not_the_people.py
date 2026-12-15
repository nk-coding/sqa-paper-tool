"""Guard: copying a project (``POST /api/projects/{id}/copy``, owners only, ADR 3 §7) gives the caller a
new project with the live files (text and binaries), main file, engine, settings, project papers,
citation keys and the claims (anchors re-found by quote, evidence kept) — but no other members, share
links or comments. Viewers, editors, strangers and share-link guests cannot copy."""
# ruff: noqa: F811

from db_fixtures import add_member, app, ready_paper, signed_in, temp_db  # noqa: F401
from test_projects_support import files_by_path, live_text, owner_with_project, share_link  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import refs

SENTENCE = "Attention is all you need for this claim."
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256))


def _source(app):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    tree = files_by_path(owner, pid)
    intro = tree["sections/introduction.tex"]["id"]
    text = owner.get(f"/api/projects/{pid}/files/{intro}/raw").text + f"\n{SENTENCE}\n"
    assert owner.post(f"/api/projects/{pid}/files/upload", data={"path": "sections/introduction.tex"},
                      files={"file": ("introduction.tex", text.encode())}).status_code < 300
    assert owner.post(f"/api/projects/{pid}/files/upload", data={"path": "img/fig.png"},
                      files={"file": ("fig.png", PNG)}).status_code < 300
    owner.patch(f"/api/projects/{pid}", json={"engine": "xelatex", "settings": {"auto_compile": True}})
    paper = ready_paper()
    with db.connection() as conn:
        conn.execute("INSERT INTO project_papers (project_id, paper_id, source) VALUES (%s, %s, 'search')",
                     (pid, paper["id"]))
        refs.regenerate(conn, pid)  # what adding it through Related work does
    start = text.index(SENTENCE)
    claim = owner.post(f"/api/projects/{pid}/claims", json={
        "file_id": intro, "start": start, "end": start + len(SENTENCE),
        "evidence": [{"paper": f"{paper['ref']}#s:3"}]})
    assert claim.status_code == 201, claim.text
    thread = owner.post(f"/api/projects/{pid}/threads", json={
        "file_id": intro, "start": start, "end": start + 9, "body": "Check this"})
    assert thread.status_code == 201, thread.text
    share_link(owner, pid, "viewer")
    return owner, pid, paper


def test_the_owner_copies_files_references_and_claims_but_not_members_links_or_comments(app, live_text):
    owner, pid, paper = _source(app)
    member, member_row = signed_in(app)
    add_member(owner, pid, member_row["id"], "editor")
    with db.connection() as conn:  # the copier: the owner
        reader_row = conn.execute("SELECT owner_id AS id FROM projects WHERE id = %s", (pid,)).fetchone()
    reader = owner
    resp = reader.post(f"/api/projects/{pid}/copy", json={"title": "My copy"})
    assert resp.status_code == 201, resp.text
    copy = resp.json()
    cid = copy["id"]
    assert (copy["title"], copy["role"], copy["engine"]) == ("My copy", "owner", "xelatex")
    assert copy["settings"] == {"auto_compile": True} and copy["owner"]["id"] == str(reader_row["id"])
    members = reader.get(f"/api/projects/{cid}/members").json()
    assert [(m["user_id"], m["role"]) for m in members] == [(str(reader_row["id"]), "owner")]
    assert member.get(f"/api/projects/{cid}").status_code == 404

    src, dst = files_by_path(owner, pid), files_by_path(reader, cid)
    assert set(src) == set(dst) and dst["sqa-refs.bib"]["generated"] == "sqa-refs"
    for path in ("main.tex", "sections/introduction.tex", "img/fig.png", "sqa-refs.bib"):
        a = owner.get(f"/api/projects/{pid}/files/{src[path]['id']}/raw").content
        b = reader.get(f"/api/projects/{cid}/files/{dst[path]['id']}/raw").content
        assert a == b, path

    claims = reader.get(f"/api/projects/{cid}/claims").json()
    assert len(claims) == 1 and claims[0]["anchor"]["quote"] == SENTENCE
    assert claims[0]["anchor"]["file_id"] == dst["sections/introduction.tex"]["id"]
    assert [(e["paper_ref"], e["item_key"]) for e in claims[0]["evidence"]] == [(paper["ref"], "s:3")]
    assert reader.get(f"/api/projects/{cid}/threads").json() == []
    assert reader.get(f"/api/projects/{cid}/share-links").json() == []
    held = reader.get(f"/api/projects/{cid}/papers").json()  # the copy owns a clone (ADR 3 §2)
    assert [p["ref"] for p in held] == [paper["ref"]] and held[0]["id"] != str(paper["id"])
    assert held[0]["current_file_id"] != str(paper["current_file_id"]) and held[0]["state"] == "ready"
    assert claims[0]["evidence"][0]["paper_id"] == held[0]["id"]
    with db.connection() as conn:
        count = "SELECT count(*) AS n FROM project_bib_keys WHERE project_id = %s"
        keys, copied = (conn.execute(count, (p,)).fetchone() for p in (pid, cid))
    assert keys["n"] == copied["n"] == 1


def test_strangers_and_share_link_guests_cannot_copy(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    link = share_link(owner, pid, "editor")
    stranger, _ = signed_in(app)
    assert stranger.post(f"/api/projects/{pid}/copy", json={"title": "x"}).status_code == 404
    guest = stranger.post(f"/api/projects/{pid}/copy", json={"title": "x"},
                          headers={"X-Share-Token": link["token"]})
    assert guest.status_code == 403
    assert owner.post(f"/api/projects/{pid}/copy", json={"title": ""}).status_code == 422


def test_viewers_and_editors_cannot_copy(app, live_text):
    owner, _, project = owner_with_project(app)
    pid = project["id"]
    for role in ("viewer", "commenter", "editor"):
        member, row = signed_in(app)
        add_member(owner, pid, row["id"], role)
        resp = member.post(f"/api/projects/{pid}/copy", json={"title": "mine"})
        assert resp.status_code == 403, (role, resp.text)
    assert owner.post(f"/api/projects/{pid}/copy", json={"title": "mine"}).status_code == 201
