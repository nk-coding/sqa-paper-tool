"""Guard (Postgres, ADR 3 §2): adding a DOI another project holds creates the adding project's own
row; the lookup answers only for the own project (no existence oracle); metadata edits stay in the
project that made them; the database refuses to link, key or cite another project's row."""
# ruff: noqa: F811

import uuid

import psycopg
import pytest
from db_fixtures import app, temp_db  # noqa: F401
from reorg_core_support import member_with_project, unique_doi

from sqa_papers import db


def _with_pdf(paper_id: str) -> str:
    """Pretend the paper has an analysed PDF; returns its sha256."""
    sha = uuid.uuid4().hex * 2
    with db.connection() as conn:
        f = conn.execute(
            "INSERT INTO paper_files (paper_id, sha256, size, version, status) "
            "VALUES (%s, %s, 1, 1, 'ready') RETURNING id",
            (paper_id, sha),
        ).fetchone()
        conn.execute(
            "UPDATE papers SET current_file_id = %s, state = 'ready' WHERE id = %s", (f["id"], paper_id)
        )
    return sha


def test_the_same_doi_in_two_projects_is_two_rows_and_the_lookup_says_nothing_about_the_other(app):
    alice, _, a = member_with_project(app, "Alice's survey")
    bob, _, b = member_with_project(app, "Bob's thesis")
    doi = unique_doi()
    first = alice.post(f"/api/projects/{a['id']}/papers", json={"identifier": doi}).json()
    sha = _with_pdf(first["id"])

    for body in ({"identifier": f"https://doi.org/{doi}"}, {"sha256": sha}):
        found = bob.post(f"/api/projects/{b['id']}/papers/lookup", json=body)
        assert found.json() == {"exists": False, "in_project": False, "paper": None}
    assert bob.post(f"/api/projects/{b['id']}/papers", json={"sha256": sha}).status_code == 404

    own = bob.post(f"/api/projects/{b['id']}/papers", json={"identifier": doi}).json()
    assert own["id"] != first["id"] and own["created"] is True and own["reused"] is False
    assert own["ref"] == first["ref"] == f"doi:{doi}" and own["current_file_id"] is None
    assert "project_id" not in own and "created_by" not in own
    again = bob.post(f"/api/projects/{b['id']}/papers", json={"identifier": doi}).json()
    assert again["id"] == own["id"] and again["already"] is True
    assert bob.post(f"/api/projects/{b['id']}/papers/lookup", json={"identifier": doi}).json()["in_project"]


def test_a_metadata_edit_changes_only_the_editing_projects_row(app):
    alice, _, a = member_with_project(app)
    bob, _, b = member_with_project(app)
    doi = unique_doi()
    mine = alice.post(f"/api/projects/{a['id']}/papers", json={"identifier": doi}).json()
    theirs = bob.post(f"/api/projects/{b['id']}/papers", json={"identifier": doi}).json()
    edit = bob.patch(f"/api/projects/{b['id']}/papers/{theirs['id']}", json={"title": "x}, note = {evil"})
    assert edit.status_code == 200, edit.text
    assert alice.get(f"/api/projects/{a['id']}/papers/{mine['id']}").json()["title"] != "x}, note = {evil"
    assert bob.patch(f"/api/projects/{b['id']}/papers/{mine['id']}", json={"title": "t"}).status_code == 404


@pytest.mark.parametrize("table", ["project_papers", "project_bib_keys", "claim_evidence"])
def test_the_database_refuses_to_point_one_projects_rows_at_anothers_paper(app, table):
    alice, _, a = member_with_project(app)
    _bob, _, b = member_with_project(app)
    paper = alice.post(f"/api/projects/{a['id']}/papers", json={"identifier": unique_doi()}).json()
    with pytest.raises(psycopg.errors.CheckViolation), db.connection() as conn:
        if table == "project_papers":
            conn.execute(
                "INSERT INTO project_papers (project_id, paper_id, source) VALUES (%s, %s, 'search')",
                (b["id"], paper["id"]),
            )
        elif table == "project_bib_keys":
            conn.execute(
                "INSERT INTO project_bib_keys (project_id, key, paper_id, source) "
                "VALUES (%s, 'k', %s, 'managed')",
                (b["id"], paper["id"]),
            )
        else:
            anchor = conn.execute(
                "INSERT INTO anchors (project_id, quote) VALUES (%s, 'q') RETURNING id", (b["id"],)
            ).fetchone()
            claim = conn.execute(
                "INSERT INTO claims (project_id, anchor_id, kind) VALUES (%s, %s, 'free') RETURNING id",
                (b["id"], anchor["id"]),
            ).fetchone()
            conn.execute(
                "INSERT INTO claim_evidence (claim_id, paper_id, item_key) VALUES (%s, %s, 's:1')",
                (claim["id"], paper["id"]),
            )
