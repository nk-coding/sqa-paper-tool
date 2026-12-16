"""Guard: comments, claims and their checks through the REST routes — viewers read, commenters
annotate, evidence must name an existing item, verification and evidence suggestions run over the
cited project papers, and every change publishes a project event."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from reorg_agents_support import held_paper
from writing_fakes import add_file, fakes, make_project, override_project_gates, unknown_rel  # noqa: F401

from sqa_papers import db
from sqa_papers.writing import refs


@pytest.fixture
def gated(app, fakes):
    override_project_gates(app)
    yield app
    app.dependency_overrides.clear()


def _project(app, fakes):
    owner_client, owner = signed_in(app)
    viewer_client, viewer = signed_in(app)
    pid = make_project(owner, {str(viewer["id"]): "viewer"})
    paper = held_paper(pid)
    with db.connection() as conn:
        key = refs.add(conn, pid, user_id=str(owner["id"]), paper_id=str(paper["id"]))["key"]
    text = f"Intro. Attention sentence 1 matters a lot \\cite{{{key}}}. Other text.\n"
    fid = add_file(fakes, pid, "main.tex", text)
    return owner_client, viewer_client, pid, fid, paper, text


def test_comment_threads_need_the_commenter_role(gated, fakes):
    owner, viewer, pid, fid, _paper, _text = _project(gated, fakes)
    body = {"file_id": fid, "start": 0, "end": 6, "body": "Too short?"}
    assert viewer.post(f"/api/projects/{pid}/threads", json=body).status_code == 403
    thread = owner.post(f"/api/projects/{pid}/threads", json=body).json()
    assert thread["anchor"]["quote"] == "Intro." and thread["comments"][0]["body"] == "Too short?"
    reply = owner.post(f"/api/projects/{pid}/threads/{thread['id']}/comments", json={"body": "Yes"})
    assert reply.status_code == 201
    listed = viewer.get(f"/api/projects/{pid}/threads").json()
    assert [len(t["comments"]) for t in listed] == [2]
    resolved = owner.post(f"/api/projects/{pid}/threads/{thread['id']}/resolve").json()
    assert resolved["resolved_at"]
    assert viewer.get(f"/api/projects/{pid}/threads", params={"resolved": "false"}).json() == []
    assert "comments" in {e[1] for e in fakes.events.sent}


def test_claims_link_existing_items_and_verify_against_the_cited_paper(gated, fakes):
    owner, viewer, pid, fid, paper, text = _project(gated, fakes)
    scan = viewer.get(f"/api/projects/{pid}/claims/scan").json()
    assert len(scan) == 1 and scan[0]["claim_id"] is None
    site = scan[0]
    bad = {
        "file_id": fid,
        "start": site["start"],
        "end": site["end"],
        "evidence": [{"paper": paper["ref"], "item_key": "s:404"}],
    }
    assert owner.post(f"/api/projects/{pid}/claims", json=bad).status_code == 404
    good = {**bad, "evidence": [{"paper": f"{paper['ref']}#s:1"}]}
    claim = owner.post(f"/api/projects/{pid}/claims", json=good).json()
    assert claim["kind"] == "citation" and claim["cite_keys"] == site["keys"]
    assert claim["evidence"][0]["item_key"] == "s:1" and claim["evidence"][0]["text"].startswith("Attention")
    assert viewer.get(f"/api/projects/{pid}/claims/scan").json()[0]["claim_id"] == claim["id"]

    checked = owner.post(f"/api/projects/{pid}/claims/{claim['id']}/verify").json()
    assert checked["status"] in ("supported", "partial")
    assert checked["verdict"]["claim"] == "Attention sentence 1 matters a lot."
    hints = owner.post(f"/api/projects/{pid}/claims/{claim['id']}/suggest-evidence").json()
    assert hints and all(h["paper_ref"] == paper["ref"] for h in hints)
    assert (
        owner.delete(f"/api/projects/{pid}/claims/{claim['id']}/evidence/{paper['id']}/s:1").status_code
        == 204
    )
    assert "claims" in {e[1] for e in fakes.events.sent}


def test_bibliography_routes_list_and_add(gated, fakes):
    owner, viewer, pid, _fid, paper, _text = _project(gated, fakes)
    rows = viewer.get(f"/api/projects/{pid}/bib").json()
    assert [r["paper_ref"] for r in rows] == [paper["ref"]] and rows[0]["source"] == "managed"
    assert viewer.post(f"/api/projects/{pid}/bib/add", json={"paper_id": str(paper["id"])}).status_code == 403
    added = owner.post(
        f"/api/projects/{pid}/bib/add", json={"identifier": f"10.9999/not-yet-{pid[:8]}"}
    ).json()
    assert added["paper_ref"] == f"doi:10.9999/not-yet-{pid[:8]}"
    with db.connection() as conn:  # a project paper without PDF (missing in Related work)
        held = conn.execute(
            "SELECT p.state FROM project_papers pp JOIN papers p ON p.id = pp.paper_id"
            " WHERE pp.project_id = %s AND pp.paper_id = %s", (pid, added["paper_id"])
        ).fetchone()
    assert held is not None and held["state"] == "registered"
    assert viewer.get(f"/api/projects/{pid}/bib/unresolved").json() == []


def test_unknown_client_positions_fall_back_to_offsets_or_409(gated, fakes):
    owner, _viewer, pid, fid, _paper, _text = _project(gated, fakes)
    rel = {"file_id": fid, "rel_start": unknown_rel(), "rel_end": unknown_rel(), "body": "Hm"}
    resp = owner.post(f"/api/projects/{pid}/threads", json=rel)
    assert resp.status_code == 409 and resp.json()["code"] == "positions_unknown"
    resp = owner.post(f"/api/projects/{pid}/threads", json={**rel, "start": 0, "end": 6})
    assert resp.status_code == 201 and resp.json()["anchor"]["quote"] == "Intro."
    assert set(resp.json()["anchor"]) == {
        "id",
        "file_id",
        "path",
        "start",
        "end",
        "quote",
        "state",
        "confidence",
        "rel_start",
        "rel_end",
        "original_quote",
        "original_path",
        "created_at",
    }


def test_an_unresolved_key_can_be_assigned_exactly(gated, fakes):
    owner, _viewer, pid, _fid, paper, _text = _project(gated, fakes)
    other = held_paper(pid)
    body = {"paper_id": str(other["id"]), "key": "smith2020typed"}
    assert owner.post(f"/api/projects/{pid}/bib/add", json=body).json()["key"] == "smith2020typed"
    assert owner.post(f"/api/projects/{pid}/bib/add", json=body).json()["key"] == "smith2020typed"
    taken = owner.post(
        f"/api/projects/{pid}/bib/add", json={"paper_id": str(paper["id"]), "key": "smith2020typed"}
    )
    assert taken.status_code == 409 and taken.json()["code"] == "key_taken"
    third = held_paper(pid)
    resp = owner.post(f"/api/projects/{pid}/bib/add", json={"paper_id": str(third["id"]), "key": "bad key,"})
    assert resp.status_code == 422
    assert "smith2020typed" in {r["key"] for r in owner.get(f"/api/projects/{pid}/bib").json()}
