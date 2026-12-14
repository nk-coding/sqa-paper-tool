"""Guards of track changes (docs/develop/track-changes.md): typing with track changes on makes
``tracked`` suggestions that leave the live text alone; only their author revises or withdraws them
(a revision that changes nothing withdraws it); editors accept or reject all pending changes at once,
per file or per author, and a stale one does not stop the others."""
# ruff: noqa: F811

import pytest
from db_fixtures import app, signed_in, temp_db  # noqa: F401
from writing_fakes import add_file, fakes, make_project, override_project_gates  # noqa: F401

TEXT = "Transformers are fast. They scale well.\n"
OTHER = "A second file. It stays as it is.\n"


@pytest.fixture
def gated(app, fakes):
    override_project_gates(app)
    yield app
    app.dependency_overrides.clear()


def _team(app, fakes):
    owner_client, owner = signed_in(app)
    commenter_client, commenter = signed_in(app)
    editor_client, editor = signed_in(app)
    pid = make_project(owner, {str(commenter["id"]): "commenter", str(editor["id"]): "editor"})
    fid = add_file(fakes, pid, "main.tex", TEXT)
    return pid, fid, (owner_client, owner), (commenter_client, commenter), (editor_client, editor)


def _track(client, pid, fid, start, end, replacement):
    resp = client.post(f"/api/projects/{pid}/suggestions",
                       json={"file_id": fid, "start": start, "end": end, "replacement": replacement,
                             "tracked": True})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _pending(client, pid):
    return client.get(f"/api/projects/{pid}/suggestions").json()


def test_typing_tracked_leaves_the_text_and_names_its_author(gated, fakes):
    pid, fid, (owner, _), (commenter, who), _ = _team(gated, fakes)
    at = TEXT.index(" fast")
    sug = _track(commenter, pid, fid, at, at, " very")
    assert sug["tracked"] is True and sug["original"] == "" and sug["updated_at"] is None
    assert sug["author"]["id"] == str(who["id"])
    assert fakes.docs.texts[fid] == TEXT
    listed = _pending(owner, pid)
    assert [(s["id"], s["tracked"]) for s in listed] == [(sug["id"], True)]


def test_only_the_author_revises_and_a_new_range_becomes_the_original(gated, fakes):
    pid, fid, (owner, _), (commenter, _), (editor, _) = _team(gated, fakes)
    at = TEXT.index("fast")
    sug = _track(commenter, pid, fid, at, at, "q")
    url = f"/api/projects/{pid}/suggestions/{sug['id']}"
    for other in (owner, editor):
        assert other.patch(url, json={"replacement": "x"}).status_code == 403
    grown = commenter.patch(url, json={"replacement": "quick", "file_id": fid, "start": at, "end": at + 4})
    assert grown.status_code == 200, grown.text
    body = grown.json()
    assert body["replacement"] == "quick" and body["original"] == "fast" and body["updated_at"]
    assert body["tracked"] is True and body["status"] == "pending"
    assert owner.post(f"{url}/accept").status_code == 200
    assert fakes.docs.texts[fid] == TEXT.replace("fast", "quick")
    assert commenter.patch(url, json={"replacement": "y"}).status_code == 409  # decided


def test_a_revision_that_changes_nothing_withdraws_the_change(gated, fakes):
    pid, fid, (owner, _), (commenter, _), _ = _team(gated, fakes)
    at = TEXT.index("fast")
    sug = _track(commenter, pid, fid, at, at + 4, "")
    resp = commenter.patch(f"/api/projects/{pid}/suggestions/{sug['id']}", json={"replacement": "fast"})
    assert resp.status_code == 200 and resp.json() == {"id": sug["id"], "status": "withdrawn"}
    assert _pending(owner, pid) == []
    assert {"suggestion_id": sug["id"], "status": "withdrawn"} in [e[2] for e in fakes.events.sent]


def test_the_author_withdraws_and_nobody_else_can(gated, fakes):
    pid, fid, (owner, _), (commenter, _), _ = _team(gated, fakes)
    sug = _track(commenter, pid, fid, 0, 0, "Big ")
    url = f"/api/projects/{pid}/suggestions/{sug['id']}"
    assert owner.delete(url).status_code == 403
    assert commenter.delete(url).status_code == 204
    assert _pending(owner, pid) == [] and fakes.docs.texts[fid] == TEXT
    assert commenter.delete(url).status_code == 404


def test_accept_all_of_one_file_applies_every_change_there_and_nothing_elsewhere(gated, fakes):
    pid, fid, (owner, _), (commenter, _), (editor, _) = _team(gated, fakes)
    other = add_file(fakes, pid, "other.tex", OTHER)
    # Same lengths: the in-memory anchors of the fake run do not follow edits.
    _track(commenter, pid, fid, TEXT.index("fast"), TEXT.index("fast") + 4, "lean")
    _track(editor, pid, fid, TEXT.index("well"), TEXT.index("well") + 4, "fine")
    elsewhere = _track(commenter, pid, other, 0, 1, "One")
    url = f"/api/projects/{pid}/suggestions/decide-all"
    assert commenter.post(url, json={"decision": "accept", "file_id": fid}).status_code == 403
    resp = owner.post(url, json={"decision": "accept", "file_id": fid})
    assert resp.status_code == 200, resp.text
    counts = {k: resp.json()[k] for k in ("accepted", "stale", "failed")}
    assert counts == {"accepted": 2, "stale": 0, "failed": 0}
    assert fakes.docs.texts[fid] == "Transformers are lean. They scale fine.\n"
    assert fakes.docs.texts[other] == OTHER
    assert [s["id"] for s in _pending(owner, pid)] == [elsewhere["id"]]


def test_reject_all_of_one_author_keeps_the_others_changes(gated, fakes):
    pid, fid, (owner, _), (commenter, c), (editor, _) = _team(gated, fakes)
    mine = _track(editor, pid, fid, 0, 0, "Big ")
    _track(commenter, pid, fid, TEXT.index("fast"), TEXT.index("fast") + 4, "quick")
    resp = owner.post(f"/api/projects/{pid}/suggestions/decide-all",
                      json={"decision": "reject", "author": str(c["id"])})
    assert resp.status_code == 200 and resp.json()["rejected"] == 1
    assert [s["id"] for s in _pending(owner, pid)] == [mine["id"]]
    assert fakes.docs.texts[fid] == TEXT


def test_a_stale_change_does_not_stop_accept_all(gated, fakes):
    pid, fid, (owner, _), (commenter, _), _ = _team(gated, fakes)
    stale = _track(commenter, pid, fid, TEXT.index("fast"), TEXT.index("fast") + 4, "quick")
    fine = _track(commenter, pid, fid, TEXT.index("well"), TEXT.index("well") + 4, "nicely")
    fakes.docs.texts[fid] = TEXT.replace("fast", "slow")  # same length: the anchor still resolves
    resp = owner.post(f"/api/projects/{pid}/suggestions/decide-all", json={"decision": "accept"})
    assert resp.status_code == 200
    out = resp.json()
    assert (out["accepted"], out["stale"]) == (1, 1)
    assert out["ids"]["stale"] == [stale["id"]] and out["ids"]["accepted"] == [fine["id"]]
    assert fakes.docs.texts[fid] == "Transformers are slow. They scale nicely.\n"
