"""Guard (Postgres, REORG §1/§3): adding a paper another project holds offers it for reuse only when
some project holds it non-confidentially; the answer never names a project or person, and a paper
held confidentially elsewhere stays out of reach (the adding project gets its own copy)."""
# ruff: noqa: F811

import uuid

from db_fixtures import app, temp_db  # noqa: F401
from reorg_core_support import member_with_project, unique_doi

from sqa_papers import db


def _with_pdf(paper_id: str) -> str:
    """Pretend the paper has an analysed PDF; returns its sha256."""
    sha = uuid.uuid4().hex * 2
    with db.connection() as conn:
        f = conn.execute("INSERT INTO paper_files (paper_id, sha256, size, version, status) "
                         "VALUES (%s, %s, 1, 1, 'ready') RETURNING id", (paper_id, sha)).fetchone()
        conn.execute("UPDATE papers SET current_file_id = %s, state = 'ready' WHERE id = %s",
                     (f["id"], paper_id))
    return sha


def test_an_open_paper_is_offered_and_linked_without_naming_its_project(app):
    alice, _, a = member_with_project(app, "Alice's survey")
    bob, _, b = member_with_project(app, "Bob's thesis")
    doi = unique_doi()
    first = alice.post(f"/api/projects/{a['id']}/papers", json={"identifier": doi})
    assert first.status_code == 201 and first.json()["created"] is True
    _with_pdf(first.json()["id"])

    found = bob.post(f"/api/projects/{b['id']}/papers/lookup", json={"identifier": f"https://doi.org/{doi}"})
    assert found.status_code == 200
    body = found.json()
    assert body["exists"] is True and body["in_project"] is False and body["paper"]["state"] == "ready"
    assert set(body["paper"]) == {"title", "authors", "year", "doi", "arxiv_id", "state"}
    text = found.text
    assert a["id"] not in text and "Alice" not in text and a["slug"] not in text

    linked = bob.post(f"/api/projects/{b['id']}/papers", json={"identifier": doi}).json()
    assert linked["id"] == first.json()["id"] and linked["reused"] is True and linked["source"] == "reuse"
    assert "created_by" not in linked and "added_by" in linked


def test_a_confidential_paper_is_never_offered_and_never_shared(app):
    alice, _, a = member_with_project(app)
    bob, _, b = member_with_project(app)
    doi = unique_doi()
    secret = alice.post(f"/api/projects/{a['id']}/papers", json={"identifier": doi}).json()
    assert alice.patch(f"/api/projects/{a['id']}/papers/{secret['id']}",
                       json={"confidential": True}).status_code == 200
    sha = _with_pdf(secret["id"])

    assert bob.post(f"/api/projects/{b['id']}/papers/lookup",
                    json={"identifier": doi}).json() == {"exists": False, "in_project": False, "paper": None}
    assert bob.post(f"/api/projects/{b['id']}/papers/lookup",
                    json={"sha256": sha}).json()["exists"] is False
    own = bob.post(f"/api/projects/{b['id']}/papers", json={"identifier": doi}).json()
    assert own["id"] != secret["id"] and own["reused"] is False and own["state"] == "registered"
    assert own["doi"] == doi and own["current_file_id"] is None
    assert bob.get(f"/api/projects/{b['id']}/papers/{secret['id']}").status_code == 404
    # a second add finds Bob's own copy, not the confidential original
    again = bob.post(f"/api/projects/{b['id']}/papers", json={"identifier": doi}).json()
    assert again["id"] == own["id"] and again["already"] is True
