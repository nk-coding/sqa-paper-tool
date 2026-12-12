"""Guard: accepting a suggestion applies it only to the text it was made against. When that text
changed (even with the anchor still resolving) the suggestion turns ``stale`` and accept is 409."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from writing_fakes import add_file, fakes, make_project, override_project_gates  # noqa: F401

TEXT = "Transformers are fast. They scale well.\n"


@pytest.fixture
def gated(app, fakes):
    override_project_gates(app)
    yield app
    app.dependency_overrides.clear()


def _setup(app, fakes):
    owner_client, owner = signed_in(app)
    commenter_client, commenter = signed_in(app)
    pid = make_project(owner, {str(commenter["id"]): "commenter"})
    fid = add_file(fakes, pid, "main.tex", TEXT)
    start = TEXT.index("fast")
    resp = commenter_client.post(
        f"/api/projects/{pid}/suggestions",
        json={"file_id": fid, "start": start, "end": start + 4, "replacement": "quick"},
    )
    assert resp.status_code == 201, resp.text
    return owner_client, commenter_client, pid, fid, resp.json()


def test_a_fresh_suggestion_applies_on_accept(gated, fakes):
    owner, commenter, pid, fid, sug = _setup(gated, fakes)
    assert sug["status"] == "pending" and sug["original"] == "fast" and sug["author_kind"] == "user"
    assert fakes.docs.texts[fid] == TEXT  # nothing applied before accept
    assert commenter.post(f"/api/projects/{pid}/suggestions/{sug['id']}/accept").status_code == 403
    resp = owner.post(f"/api/projects/{pid}/suggestions/{sug['id']}/accept")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "accepted"
    assert fakes.docs.texts[fid] == TEXT.replace("fast", "quick")
    assert owner.post(f"/api/projects/{pid}/suggestions/{sug['id']}/accept").status_code == 409


def test_a_changed_text_makes_the_suggestion_stale(gated, fakes):
    owner, _commenter, pid, fid, sug = _setup(gated, fakes)
    fakes.docs.texts[fid] = TEXT.replace("fast", "slow")  # same length: the anchor still resolves
    resp = owner.post(f"/api/projects/{pid}/suggestions/{sug['id']}/accept")
    assert resp.status_code == 409 and resp.json()["code"] == "stale"
    assert fakes.docs.texts[fid] == TEXT.replace("fast", "slow")  # untouched
    listed = owner.get(f"/api/projects/{pid}/suggestions", params={"status": "stale"}).json()
    assert [s["id"] for s in listed] == [sug["id"]]
    assert owner.get(f"/api/projects/{pid}/suggestions").json() == []


def test_an_orphaned_anchor_makes_the_suggestion_stale(gated, fakes):
    owner, _commenter, pid, fid, sug = _setup(gated, fakes)
    fakes.docs.texts[fid] = "Short.\n"
    resp = owner.post(f"/api/projects/{pid}/suggestions/{sug['id']}/accept")
    assert resp.status_code == 409
    assert fakes.docs.texts[fid] == "Short.\n"


def test_suggestions_on_generated_files_are_refused(gated, fakes):
    owner_client, owner = signed_in(gated)
    pid = make_project(owner)
    from sqa_papers import db

    with db.connection() as conn:
        fid = str(
            fakes.store.create_text_file(
                conn, pid, "sqa-refs.bib", "@misc{a,}\n", fakes.actor("system"), generated="sqa-refs"
            )["id"]
        )
    resp = owner_client.post(
        f"/api/projects/{pid}/suggestions", json={"file_id": fid, "start": 0, "end": 5, "replacement": "x"}
    )
    assert resp.status_code == 409 and resp.json()["code"] == "read_only"


def test_an_insert_only_suggestion_applies_at_its_position(gated, fakes):
    owner_client, owner = signed_in(gated)
    pid = make_project(owner)
    fid = add_file(fakes, pid, "main.tex", TEXT)
    at = TEXT.index(" fast")
    resp = owner_client.post(
        f"/api/projects/{pid}/suggestions",
        json={"file_id": fid, "start": at, "end": at, "replacement": " very"},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["original"] == "" and resp.json()["turn_id"] is None
    accepted = owner_client.post(f"/api/projects/{pid}/suggestions/{resp.json()['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    assert fakes.docs.texts[fid] == TEXT.replace(" fast", " very fast")
